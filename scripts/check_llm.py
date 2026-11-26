#!/usr/bin/env python3
"""Check that the team's LLM providers work. Uses only the Python standard library.

Usage (from the project root):   python3 scripts/check_llm.py

It reads .env, sends one tiny prompt to every configured Azure deployment and to the
configured Gemini model, and lists the Gemini models your key can use.
It never prints API keys.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROMPT = "Reply with exactly the word: OK"
MAX_TOKENS = 600  # generous: reasoning models spend tokens thinking before they answer


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        env[key.strip()] = value
    return env


def request(url: str, headers: dict[str, str], body: dict | None = None, timeout: int = 90):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", **headers},
        method="POST" if body is not None else "GET",
    )
    start = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read())
    return payload, time.time() - start


def explain_http_error(err: urllib.error.HTTPError) -> str:
    detail = err.read().decode(errors="replace")[:400].replace("\n", " ")
    hints = {
        401: "key rejected: check the API key in .env",
        403: "access denied: check the key or your subscription permissions",
        404: "not found: check the endpoint, the deployment name or the model name",
        429: "rate limit or quota: this deployment may have 0 quota; check Foundry → Quotas",
    }
    return f"HTTP {err.code} ({hints.get(err.code, 'see detail')}) · {detail}"


def check_azure(env: dict[str, str]) -> bool:
    endpoint = env.get("AZURE_OPENAI_ENDPOINT", "").rstrip("/")
    key = env.get("AZURE_OPENAI_API_KEY", "")
    version = env.get("AZURE_OPENAI_API_VERSION", "")
    if not endpoint or "<your-resource>" in endpoint or not key:
        print("Azure  · not configured yet (skipped)")
        return False
    ok_any = False
    for role in ("fast", "strong", "coder"):
        deployment = env.get(f"AZURE_OPENAI_DEPLOYMENT_{role.upper()}", "")
        if not deployment:
            continue
        messages = [{"role": "user", "content": PROMPT}]
        if version:
            url = f"{endpoint}/openai/deployments/{deployment}/chat/completions?api-version={version}"
            body = {"messages": messages, "max_completion_tokens": MAX_TOKENS}
        else:
            url = f"{endpoint}/openai/v1/chat/completions"
            body = {"model": deployment, "messages": messages, "max_completion_tokens": MAX_TOKENS}
        try:
            data, secs = request(url, {"api-key": key}, body)
            reply = (data["choices"][0]["message"].get("content") or "").strip()
            usage = data.get("usage", {})
            status = "OK" if reply else "EMPTY REPLY (raise max tokens)"
            print(
                f"Azure  · [{role}] deployment='{deployment}' model='{data.get('model')}' · {status} "
                f"in {secs:.1f}s · reply={reply[:40]!r} · tokens={usage.get('total_tokens')}"
            )
            ok_any = ok_any or bool(reply)
        except urllib.error.HTTPError as err:
            print(f"Azure  · [{role}] deployment='{deployment}' · {explain_http_error(err)}")
        except Exception as err:  # network, DNS, JSON shape
            print(f"Azure  · [{role}] deployment='{deployment}' · ERROR {type(err).__name__}: {err}")
    return ok_any


def check_gemini(env: dict[str, str]) -> bool:
    key = env.get("GEMINI_API_KEY") or env.get("GOOGLE_API_KEY") or ""
    if not key:
        print("Gemini · not configured yet (skipped)")
        return False
    base = "https://generativelanguage.googleapis.com/v1beta"
    headers = {"x-goog-api-key": key}
    try:
        data, _ = request(f"{base}/models?pageSize=200", headers)
        names = sorted(
            m["name"].split("/", 1)[1]
            for m in data.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
            and m["name"].split("/", 1)[1].startswith("gemini")
        )
        print(f"Gemini · models your key can use ({len(names)}): {', '.join(names)}")
    except urllib.error.HTTPError as err:
        print(f"Gemini · listing models failed · {explain_http_error(err)}")
        return False
    model = env.get("GEMINI_MODEL_VALIDATOR", "")
    if not model:
        print("Gemini · set GEMINI_MODEL_VALIDATOR in .env to one of the names above, then rerun")
        return False
    body = {"contents": [{"parts": [{"text": PROMPT}]}], "generationConfig": {"maxOutputTokens": MAX_TOKENS}}
    try:
        data, secs = request(f"{base}/models/{model}:generateContent", headers, body)
        parts = data["candidates"][0].get("content", {}).get("parts", [])
        reply = "".join(p.get("text", "") for p in parts).strip()
        status = "OK" if reply else "EMPTY REPLY (raise max tokens)"
        print(f"Gemini · model='{model}' · {status} in {secs:.1f}s · reply={reply[:40]!r}")
        return bool(reply)
    except urllib.error.HTTPError as err:
        print(f"Gemini · model='{model}' · {explain_http_error(err)}")
    except Exception as err:
        print(f"Gemini · model='{model}' · ERROR {type(err).__name__}: {err}")
    return False


def main() -> int:
    env = load_env(ROOT / ".env")
    if not env:
        print("No .env found. Run:  cp .env.example .env   then fill in your values.")
        return 1
    azure_ok = check_azure(env)
    gemini_ok = check_gemini(env)
    print()
    if azure_ok and gemini_ok:
        print("Both providers work: builders on Azure, independent validator on Gemini.")
    elif azure_ok or gemini_ok:
        print("One provider works. That is enough to start; the second one adds validator independence.")
    else:
        print("No provider works yet. Share the output above (it contains no keys) with the team.")
    return 0 if (azure_ok or gemini_ok) else 2


if __name__ == "__main__":
    sys.exit(main())
