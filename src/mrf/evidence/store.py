"""SQLite-backed evidence store (BLUEPRINT C7; spec 00 §5–§6).

One table, ``evidence``, in ``factory.db`` by default (the path is injectable for tests). Evidence is
immutable: adding the same item twice is a no-op, adding a *different* item under an existing ID raises.
Artifacts (plots, parity reports, logs) are hashed with SHA-256; when an audit log is attached, every
addition is written to it with the artifact hash and a content hash, so later tampering is detectable.

Typical use::

    store = EvidenceStore()
    store.add(make_evidence("0007", EvidenceType.MET, "GINI-HOLDOUT", title="Gini, holdout sample",
                            value=0.48812, display="0.488", source="mrf.metrics", produced_by="metrics v0.1"))
    store.evidence_map("0007")      # {"MET-GINI-HOLDOUT": Evidence(...)} for the renderer and fact-checker
    store.export_index("0007")      # runs/0007/evidence/index.json
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mrf import config
from mrf.config import sha256_file
from mrf.schemas import Evidence, EvidenceType, evidence_id, short_ref

if TYPE_CHECKING:  # pragma: no cover
    from mrf.audit import AuditLog

_SCHEMA = """
CREATE TABLE IF NOT EXISTS evidence (
    id          TEXT PRIMARY KEY,
    run_id      TEXT NOT NULL,
    type        TEXT NOT NULL,
    slug        TEXT NOT NULL,
    title       TEXT NOT NULL,
    value_json  TEXT,
    display     TEXT,
    unit        TEXT,
    source      TEXT NOT NULL,
    locator     TEXT,
    sha256      TEXT,
    produced_by TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    UNIQUE (run_id, type, slug)
);
CREATE INDEX IF NOT EXISTS ix_evidence_run_type ON evidence (run_id, type);
"""

_COLUMNS = "id, run_id, type, slug, title, value_json, display, unit, source, locator, sha256, produced_by, created_at"


class EvidenceNotFoundError(KeyError):
    """No evidence with that ID (or reference) exists."""


class DuplicateEvidenceError(ValueError):
    """A different evidence item already exists under the same ID. Evidence is immutable."""


def _json_default(obj: Any) -> Any:
    if hasattr(obj, "tolist") and callable(obj.tolist):  # numpy arrays and scalars
        return obj.tolist()
    if hasattr(obj, "item") and callable(obj.item):
        return obj.item()
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, Path):
        return obj.as_posix()
    raise TypeError(f"value of type {type(obj).__name__} is not JSON serialisable")


def canonical_json(obj: Any) -> str:
    """Deterministic JSON: sorted keys, no whitespace, UTF-8 kept."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=_json_default)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def content_hash(ev: Evidence) -> str:
    """SHA-256 over the evidence content (everything except ``created_at``), stable across re-adds."""
    payload = ev.model_dump(mode="json", exclude={"created_at", "value"})
    payload["value"] = json.loads(canonical_json(ev.value))  # tuples, numpy scalars -> plain JSON
    return sha256_text(canonical_json(payload))


def make_evidence(
    run_id: str,
    etype: EvidenceType | str,
    slug: str,
    *,
    title: str,
    source: str,
    produced_by: str,
    value: Any = None,
    display: str | None = None,
    unit: str | None = None,
    locator: str | None = None,
    sha256: str | None = None,
) -> Evidence:
    """Build an Evidence item with its contract ID ``E-<run>-<TYPE>-<SLUG>`` (C7)."""
    et = EvidenceType(etype)
    return Evidence(
        id=evidence_id(run_id, et, slug),
        run_id=run_id,
        type=et,
        slug=slug,
        title=title,
        value=value,
        display=display,
        unit=unit,
        source=source,
        locator=locator,
        sha256=sha256,
        produced_by=produced_by,
    )


_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9_.\-]+")


class EvidenceStore:
    """Evidence for every run, in one SQLite table. Safe to share across threads (one connection per call)."""

    def __init__(
        self,
        db_path: Path | str | None = None,
        *,
        runs_dir: Path | str | None = None,
        root: Path | str | None = None,
        audit: AuditLog | None = None,
    ) -> None:
        self.db_path = Path(db_path) if db_path is not None else config.db_path()
        self.runs_dir = Path(runs_dir) if runs_dir is not None else config.runs_dir()
        self.root = Path(root) if root is not None else config.data_root()
        self.audit = audit
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    # ---------------------------------------------------------------- connection

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=30)
        try:
            with conn:  # commit on success, roll back on error
                yield conn
        finally:
            conn.close()

    # ---------------------------------------------------------------- writing

    def add(self, ev: Evidence) -> Evidence:
        """Store one item. Re-adding identical content is a no-op; different content raises."""
        return self.add_many([ev])[0]

    def add_many(self, items: Iterable[Evidence]) -> list[Evidence]:
        """Store several items in one transaction (all or nothing)."""
        items = list(items)
        for ev in items:
            expected = evidence_id(ev.run_id, ev.type, ev.slug)
            if ev.id != expected:
                raise ValueError(
                    f"evidence id {ev.id!r} does not match its run, type and slug ({expected!r})"
                )
        stored: list[Evidence] = []
        added: list[Evidence] = []
        with self._connect() as conn:
            for ev in items:
                row = conn.execute(f"SELECT {_COLUMNS} FROM evidence WHERE id = ?", (ev.id,)).fetchone()
                if row is not None:
                    existing = _row_to_evidence(row)
                    if content_hash(existing) != content_hash(ev):
                        raise DuplicateEvidenceError(
                            f"evidence {ev.id} already exists with different content; evidence is immutable, "
                            "so use a new slug (e.g. add an iteration suffix)"
                        )
                    stored.append(existing)
                    continue
                conn.execute(
                    f"INSERT INTO evidence ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        ev.id,
                        ev.run_id,
                        ev.type.value,
                        ev.slug,
                        ev.title,
                        None if ev.value is None else canonical_json(ev.value),
                        ev.display,
                        ev.unit,
                        ev.source,
                        ev.locator,
                        ev.sha256,
                        ev.produced_by,
                        ev.created_at.astimezone(UTC).isoformat(),
                    ),
                )
                stored.append(ev)
                added.append(ev)
        if self.audit is not None:
            for ev in added:
                self._audit_added(ev)
        return stored

    def add_artifact(
        self,
        run_id: str,
        etype: EvidenceType | str,
        slug: str,
        path: Path | str,
        *,
        title: str,
        produced_by: str,
        copy: bool = False,
        source: str | None = None,
        locator: str | None = None,
        value: Any = None,
        display: str | None = None,
        unit: str | None = None,
    ) -> Evidence:
        """Hash a file and store it as evidence.

        ``copy=True`` copies the file into ``runs/<run_id>/evidence/`` first, and ``source`` then points at
        the copy. Paths under the repo root are stored relative to it, so the index works on a fresh clone.
        """
        src = Path(path)
        if not src.is_file():
            raise FileNotFoundError(f"artifact not found: {src}")
        digest = sha256_file(src)
        if copy:
            ext = "".join(src.suffixes[-1:])
            dest = self.evidence_dir(run_id) / (
                _SAFE_NAME_RE.sub("_", short_ref(EvidenceType(etype), slug)) + ext
            )
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            src = dest
        ev = make_evidence(
            run_id,
            etype,
            slug,
            title=title,
            source=source if source is not None else self._relative(src),
            produced_by=produced_by,
            value=value,
            display=display,
            unit=unit,
            locator=locator,
            sha256=digest,
        )
        return self.add(ev)

    def verify_artifact(self, eid: str) -> bool:
        """Recompute an artifact's SHA-256 from its ``source`` path; False if missing or changed."""
        ev = self.get(eid)
        if ev.sha256 is None:
            raise ValueError(f"evidence {eid} has no artifact hash")
        path = Path(ev.source)
        if not path.is_absolute():
            path = self.root / path
        return path.is_file() and sha256_file(path) == ev.sha256

    # ---------------------------------------------------------------- reading

    def get(self, eid: str) -> Evidence:
        with self._connect() as conn:
            row = conn.execute(f"SELECT {_COLUMNS} FROM evidence WHERE id = ?", (eid,)).fetchone()
        if row is None:
            raise EvidenceNotFoundError(eid)
        return _row_to_evidence(row)

    def get_ref(self, run_id: str, ref: str) -> Evidence:
        """Resolve a run-implicit reference such as 'MET-GINI-HOLDOUT'."""
        etype, sep, slug = ref.partition("-")
        try:
            if not sep:
                raise ValueError(ref)
            return self.get(evidence_id(run_id, EvidenceType(etype), slug))
        except (EvidenceNotFoundError, ValueError) as exc:
            raise EvidenceNotFoundError(f"{ref} in run {run_id}") from exc

    def list_run(self, run_id: str, etype: EvidenceType | str | None = None) -> list[Evidence]:
        """All evidence for a run, optionally of one type, ordered by ID."""
        sql = f"SELECT {_COLUMNS} FROM evidence WHERE run_id = ?"
        params: list[Any] = [run_id]
        if etype is not None:
            sql += " AND type = ?"
            params.append(EvidenceType(etype).value)
        with self._connect() as conn:
            rows = conn.execute(sql + " ORDER BY id", params).fetchall()
        return [_row_to_evidence(r) for r in rows]

    def run_ids(self) -> list[str]:
        with self._connect() as conn:
            return [r[0] for r in conn.execute("SELECT DISTINCT run_id FROM evidence ORDER BY run_id")]

    def evidence_map(self, run_id: str) -> dict[str, Evidence]:
        """{short ref: Evidence} for one run: the input of the renderer and the fact-checker."""
        return {ev.ref: ev for ev in self.list_run(run_id)}

    def catalogue(
        self, run_id: str, types: Iterable[EvidenceType | str] | None = None
    ) -> list[dict[str, Any]]:
        """What a writer agent may cite: reference, title, type, display text and unit. No rows, no raw data."""
        wanted = {EvidenceType(t).value for t in types} if types is not None else None
        out = []
        for ev in self.list_run(run_id):
            if wanted is not None and ev.type.value not in wanted:
                continue
            out.append(
                {
                    "ref": ev.ref,
                    "type": ev.type.value,
                    "title": ev.title,
                    "display": ev.display,
                    "unit": ev.unit,
                    "has_value": ev.display is not None or ev.value is not None,
                }
            )
        return out

    # ---------------------------------------------------------------- export

    def evidence_dir(self, run_id: str) -> Path:
        return self.runs_dir / run_id / "evidence"

    def export_index(self, run_id: str, path: Path | str | None = None) -> Path:
        """Write ``runs/<run_id>/evidence/index.json`` (sorted, deterministic apart from timestamps)."""
        items = self.list_run(run_id)
        out = Path(path) if path is not None else self.evidence_dir(run_id) / "index.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "run_id": run_id,
            "count": len(items),
            "evidence": [ev.model_dump(mode="json") for ev in items],
        }
        out.write_text(
            json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False, default=_json_default) + "\n"
        )
        return out

    # ---------------------------------------------------------------- helpers

    def _relative(self, path: Path) -> str:
        """Relative to the model repo, else to Proofline (run outputs), else absolute."""
        for root in (self.root, config.ROOT):
            try:
                return path.resolve().relative_to(root.resolve()).as_posix()
            except ValueError:
                continue
        return path.resolve().as_posix()

    def _audit_added(self, ev: Evidence) -> None:
        from mrf.audit import Action, AuditEvent  # local import: audit is optional for the store

        assert self.audit is not None
        self.audit.append(
            AuditEvent(
                run_id=ev.run_id,
                action=Action.EVIDENCE_ADDED,
                actor_type="system",
                actor_name=ev.produced_by,
                artefact_id=ev.id,
                sha256_after=ev.sha256,
                data={"content_sha256": content_hash(ev), "type": ev.type.value, "source": ev.source},
            )
        )


def _row_to_evidence(row: tuple[Any, ...]) -> Evidence:
    (
        eid,
        run_id,
        etype,
        slug,
        title,
        value_json,
        display,
        unit,
        source,
        locator,
        sha,
        produced_by,
        created,
    ) = row
    return Evidence(
        id=eid,
        run_id=run_id,
        type=EvidenceType(etype),
        slug=slug,
        title=title,
        value=None if value_json is None else json.loads(value_json),
        display=display,
        unit=unit,
        source=source,
        locator=locator,
        sha256=sha,
        produced_by=produced_by,
        created_at=datetime.fromisoformat(created),
    )
