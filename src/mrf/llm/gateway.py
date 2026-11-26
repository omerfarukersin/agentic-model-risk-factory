"""LLM gateway: role -> model routing, retries and fallback, record/replay, cost ledger, outbound log.

Modes (MRF_LLM_MODE): record = call the provider and save the response; replay = reuse saved responses
(no network, no key); live = call without saving. Replay misses fail loudly, so a test can never silently
call a real model.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from mrf import config, tracing
from mrf.llm.builder import BuiltPrompt, OutboundBlocked
from mrf.llm.cache import ReplayCache
from mrf.repo.settings import load_settings
from mrf.schemas import LLMCost

RETRYABLE = {429, 500, 502, 503, 504}


class CacheMiss(RuntimeError):
    """Replay mode found no recorded response for this prompt."""


class LLMUnavailable(RuntimeError):
    """Every model in the fallback chain failed."""


class ProviderError(RuntimeError):
    """An HTTP error from a provider called without its SDK (DeepSeek); shaped like google.genai's APIError."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(f"HTTP {code}: {message}")
        self.code = code


class LLMOutputError(RuntimeError):
    """The model answered, but the answer does not match the required schema (e.g. truncated JSON)."""

    def __init__(self, message: str, text: str, finish_reason: str | None) -> None:
        super().__init__(message)
        self.text = text
        self.finish_reason = finish_reason


@dataclass
class LLMResult:
    text: str
    parsed: BaseModel | None
    cost: LLMCost
    cache_hit: bool
    model_served: str | None


def _list_price(model: str | None, usage: dict[str, int]) -> float | None:
    prices = config.load_yaml("prices.yaml").get("models", {})
    entry = prices.get(model or "", {})
    if not entry or entry.get("input") is None or entry.get("output") is None:
        return None
    out_tokens = usage.get("output", 0) + usage.get("thinking", 0)  # thinking is billed as output
    return round(usage.get("input", 0) / 1e6 * entry["input"] + out_tokens / 1e6 * entry["output"], 6)


class LLMGateway:
    def __init__(
        self,
        run_id: str,
        mode: config.LLMMode | None = None,
        llm_config: dict[str, Any] | None = None,
        client: Any | None = None,
        cache_dir: Path | None = None,
        ledger_dir: Path | None = None,
        sleep: Any = time.sleep,
    ) -> None:
        self.run_id = run_id
        self.mode = mode or config.llm_mode()
        self.cfg = llm_config or config.load_yaml("llm.yaml")
        self._client = client
        env = config.env()
        self.provider = env.get("MRF_LLM_PROVIDER", "").strip() or self.cfg.get("provider", "gemini")
        if self.provider != self.cfg.get("provider", "gemini"):  # test-only provider (D-079)
            self.cfg = {**self.cfg, "provider": self.provider, "roles": self.cfg[self.provider]["roles"]}
        cache_env = env.get("MRF_LLM_CACHE_DIR", "").strip()
        self.cache = ReplayCache(
            cache_dir or (Path(cache_env) if cache_env else config.ROOT / self.cfg["cache"]["dir"])
        )
        # The model repo's proofline.yaml, then GEMINI_MODEL_<ROLE> (FAST, STRONG, CODER, VALIDATOR), replace a
        # role's first-choice model.
        repo = config.model_repo()
        self.model_overrides = dict(load_settings(repo).llm) if repo else {}
        if self.provider == "gemini":
            self.model_overrides |= {
                role: env[f"GEMINI_MODEL_{role.upper()}"].strip()
                for role in self.cfg["roles"]
                if env.get(f"GEMINI_MODEL_{role.upper()}", "").strip()
            }
        else:
            self.model_overrides = {}
        self.ledger_dir = ledger_dir or (config.runs_dir() / run_id)
        self._sleep = sleep
        self.costs: list[LLMCost] = []
        #: strings that must never leave the machine (reviewer names typed at the gates, C13)
        self.blocklist: set[str] = set()

    # ---------------------------------------------------------------- provider
    def _get_client(self) -> Any:
        if self._client is None and self.provider == "deepseek":
            api_key = config.env().get("DEEPSEEK_API_KEY")
            if not api_key:
                raise LLMUnavailable("No DEEPSEEK_API_KEY in .env")
            import httpx

            self._client = httpx.Client(
                base_url="https://api.deepseek.com",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=900,
            )
        if self._client is None:
            api_key = config.env().get("GEMINI_API_KEY") or config.env().get("GOOGLE_API_KEY")
            if not api_key:
                raise LLMUnavailable("No GEMINI_API_KEY in .env; use MRF_LLM_MODE=replay or add a key")
            from google import genai

            self._client = genai.Client(api_key=api_key)
        return self._client

    def _call(
        self,
        model: str,
        prompt: BuiltPrompt,
        schema: type[BaseModel] | None,
        max_tokens: int,
        thinking_level: str | None = None,
    ) -> dict[str, Any]:
        if self.provider == "deepseek":
            return self._call_deepseek(model, prompt, schema, max_tokens, thinking_level)
        from google.genai import types

        gen = self.cfg.get("generation", {})
        cfg = types.GenerateContentConfig(
            system_instruction=prompt.system or None,
            temperature=gen.get("temperature", 0),
            max_output_tokens=max_tokens,
            response_mime_type="application/json" if schema else None,
            response_schema=schema if schema else None,
            thinking_config=types.ThinkingConfig(thinking_level=thinking_level) if thinking_level else None,
        )
        resp = self._get_client().models.generate_content(model=model, contents=prompt.user, config=cfg)
        um = resp.usage_metadata
        usage = {
            "input": int(getattr(um, "prompt_token_count", 0) or 0),
            "output": int(getattr(um, "candidates_token_count", 0) or 0),
            "thinking": int(getattr(um, "thoughts_token_count", 0) or 0),
        }
        finish = None
        if getattr(resp, "candidates", None):
            fr = getattr(resp.candidates[0], "finish_reason", None)
            finish = getattr(fr, "name", None) or (str(fr) if fr is not None else None)
        return {
            "text": resp.text or "",
            "model_served": getattr(resp, "model_version", None),
            "usage": usage,
            "finish_reason": finish,
        }

    def _call_deepseek(
        self,
        model: str,
        prompt: BuiltPrompt,
        schema: type[BaseModel] | None,
        max_tokens: int,
        thinking_level: str | None,
    ) -> dict[str, Any]:
        """DeepSeek chat completions (OpenAI-compatible). JSON mode takes no schema, so the schema goes in the
        system prompt and the gateway validates the answer as it does for Gemini."""
        system = prompt.system
        if schema:
            system += "\n\nAnswer with one JSON object matching this JSON schema:\n" + json.dumps(
                schema.model_json_schema()
            )
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt.user}],
            "max_tokens": max_tokens,
            "temperature": self.cfg.get("generation", {}).get("temperature", 0),
            "thinking": {"type": "enabled" if thinking_level else "disabled"},
            **({"reasoning_effort": thinking_level} if thinking_level else {}),
            **({"response_format": {"type": "json_object"}} if schema else {}),
        }
        resp = self._get_client().post("/chat/completions", json=body)
        if resp.status_code != 200:
            raise ProviderError(resp.status_code, resp.text[:300])
        data = resp.json()
        u = data.get("usage") or {}
        thinking = int((u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0) or 0)
        choice = data["choices"][0]
        return {
            "text": choice["message"].get("content") or "",
            "model_served": data.get("model"),
            "usage": {
                "input": int(u.get("prompt_tokens", 0)),
                "output": int(u.get("completion_tokens", 0)) - thinking,  # thinking counted once, as output
                "thinking": thinking,
            },
            "finish_reason": choice.get("finish_reason"),
        }

    def _call_with_fallback(
        self, role: str, prompt: BuiltPrompt, schema: type[BaseModel] | None, max_tokens: int
    ) -> dict[str, Any]:
        from google.genai import errors

        role_cfg = self.cfg["roles"][role]
        first = self.model_overrides.get(role, role_cfg["model"])
        chain = list(dict.fromkeys([first, *role_cfg.get("fallback", [])]))
        attempts = int(self.cfg.get("retry", {}).get("attempts", 3))
        backoff = float(self.cfg.get("retry", {}).get("backoff_seconds", 4))
        failures: list[str] = []
        for model in chain:
            thinking = role_cfg.get("thinking_level")
            for attempt in range(attempts):
                try:
                    out = self._call(model, prompt, schema, max_tokens, thinking)
                    out["model_requested"] = model
                    out["thinking_level"] = thinking
                    return out
                except (errors.APIError, ProviderError) as err:
                    if err.code == 400 and thinking and "think" in str(err).lower():
                        failures.append(f"{model}: thinking_level not supported, retrying without it")
                        thinking = None  # this model does not take the setting: same call without it
                        continue
                    daily = err.code == 429 and "PerDay" in str(err)
                    failures.append(f"{model}: HTTP {err.code}" + (" (daily quota)" if daily else ""))
                    if err.code not in RETRYABLE:
                        raise
                    if daily:  # retrying today is pointless; go straight to the next model
                        break
                    if attempt < attempts - 1:
                        self._sleep(backoff * (attempt + 1))
        raise LLMUnavailable(f"all models failed for role '{role}': {failures}")

    # ---------------------------------------------------------------- public
    def generate(
        self,
        *,
        agent: str,
        role: str,
        prompt: BuiltPrompt,
        schema: type[BaseModel] | None = None,
        max_output_tokens: int | None = None,
    ) -> LLMResult:
        if role not in self.cfg["roles"]:
            raise KeyError(f"unknown LLM role '{role}'")
        text = prompt.system + "\n" + prompt.user
        leaked = sorted(
            b
            for b in self.blocklist
            if len(b) >= 3 and re.search(rf"(?<!\w){re.escape(b)}(?!\w)", text, re.I)
        )
        if leaked:
            raise OutboundBlocked(f"prompt for '{agent}' contains a reviewer name typed at a gate; not sent")
        max_tokens = max_output_tokens or int(self.cfg.get("generation", {}).get("max_output_tokens", 8192))
        schema_json = schema.model_json_schema() if schema else None
        key_args = dict(
            role=role,
            system=prompt.system,
            user=prompt.user,
            schema_json=schema_json,
            generation={
                "temperature": self.cfg.get("generation", {}).get("temperature", 0),
                "max_tokens": max_tokens,
                **(
                    {"provider": self.provider} if self.provider != "gemini" else {}
                ),  # never reuse across providers
                **(
                    {"thinking_level": self.cfg["roles"][role]["thinking_level"]}
                    if self.cfg["roles"][role].get("thinking_level")
                    else {}
                ),
            },
        )
        key = self.cache.key(**key_args)
        start = time.time()
        with tracing.span(f"llm:{agent}", "LLM", {"role": role, "prompt_sha256": prompt.sha256}) as sp:
            cache_hit = False
            # replay: cache only. record: reuse a recorded answer for an identical prompt, call the model
            # for anything missing and record it. live: always call, never record.
            record = self.cache.get(key) if self.mode in ("replay", "record") else None
            if record is None and self.mode in ("replay", "record"):  # a version-1 recording: migrate it
                record = self.cache.get(self.cache.legacy_key(**key_args))
                if record is not None:
                    self.cache.put(key, {**record, "key": key})
            if record is None and self.mode == "replay":
                raise CacheMiss(
                    f"no recorded response for agent '{agent}' role '{role}' (key {key[:12]}); "
                    "run once with MRF_LLM_MODE=record"
                )
            if record is not None:
                cache_hit = True
            else:
                record = self._call_with_fallback(role, prompt, schema, max_tokens)
                record.update({"key": key, "role": role, "agent": agent, "prompt_sha256": prompt.sha256})
                record["recorded_at"] = datetime.now(UTC).isoformat()
                if schema is not None:  # never cache an answer that does not parse
                    try:
                        schema.model_validate_json(record["text"])
                    except ValueError as err:
                        raise LLMOutputError(
                            f"{agent}: answer does not match {schema.__name__} "
                            f"(finish_reason={record.get('finish_reason')}): {str(err)[:200]}",
                            record["text"],
                            record.get("finish_reason"),
                        ) from err
                if self.mode == "record":
                    self.cache.put(key, record)
            latency = time.time() - start
            usage = record.get("usage", {})
            cost = LLMCost(
                run_id=self.run_id,
                agent=agent,
                provider=self.provider,
                model=record.get("model_requested", self.cfg["roles"][role]["model"]),
                served_version=record.get("model_served"),
                input_tokens=usage.get("input", 0),
                output_tokens=usage.get("output", 0),
                thinking_tokens=usage.get("thinking", 0),
                usd_list_price=_list_price(record.get("model_served"), usage)
                if _list_price(record.get("model_served"), usage) is not None
                else _list_price(record.get("model_requested"), usage),  # priced as served (S8)
                latency_s=round(latency, 3),
                cache_hit=cache_hit,
            )
            self.costs.append(cost)
            self._log_outbound(agent, role, prompt, sent=not cache_hit, cache_key=key)
            with open(self.ledger_dir / "llm_costs.jsonl", "a") as fh:  # read by mrf.kpis
                fh.write(cost.model_dump_json() + "\n")
            parsed = schema.model_validate_json(record["text"]) if schema else None
            if sp is not None:
                sp.set_outputs({"chars": len(record["text"]), "cache_hit": cache_hit})
                sp.set_attributes({"model": cost.model, "served": cost.served_version or "", "role": role})
        return LLMResult(
            text=record["text"],
            parsed=parsed,
            cost=cost,
            cache_hit=cache_hit,
            model_served=cost.served_version,
        )

    def _log_outbound(
        self, agent: str, role: str, prompt: BuiltPrompt, sent: bool, cache_key: str | None = None
    ) -> None:
        """Outbound ledger (C13): what each prompt contained (types and sizes), never the content itself."""
        self.ledger_dir.mkdir(parents=True, exist_ok=True)
        entry = {
            "ts": datetime.now(UTC).isoformat(),
            "run_id": self.run_id,
            "agent": agent,
            "role": role,
            "purpose": prompt.purpose,
            "prompt_sha256": prompt.sha256,
            "manifest": prompt.manifest,
            "sent_to_provider": sent,
            "cache_key": cache_key,  # which recorded answer this call used (lets the cache be pruned)
        }
        with open(self.ledger_dir / "outbound.jsonl", "a") as fh:
            fh.write(json.dumps(entry) + "\n")
