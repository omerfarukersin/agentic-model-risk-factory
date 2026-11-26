"""Append-only, hash-chained audit log (BLUEPRINT C14; spec 03 control C10 and §5).

One table, ``audit``, in ``factory.db`` (path injectable). Each row stores the canonical JSON of its event,
``prev_hash`` (the previous row's hash; 64 zeros for the first row) and
``row_hash = sha256(prev_hash, seq, run_seq, canonical event JSON)``. SQLite triggers refuse UPDATE and
DELETE; if someone bypasses them, ``verify_chain()`` reports the first broken row. Removing rows from the end
or rewriting the whole chain can only be caught against an external anchor: record ``head()`` somewhere else
(for example in the report) and pass it to ``verify_chain(expected_head=...)``.

``record_approval()`` is the only way gate decisions enter the log, and it enforces C2/C3 in code:

- the role must be allowed at that gate (``GATE_ROLES``);
- the reviewer must be a named person (blank or system-like names are refused: product code never
  auto-approves, docs/RULES.md rule 4);
- G4 needs a recorded G3 decision for the run, and no G4 reviewer may share a name with any G3 reviewer or model developer;
- when the findings are passed in, a G4 approval is refused while a High or Critical finding is still a draft.

``export_jsonl(run_id)`` writes ``runs/<run_id>/audit.jsonl``; ``verify_jsonl()`` re-checks such a file.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from mrf import config
from mrf.schemas import (
    GATE_ROLES,
    Approval,
    Finding,
    Gate,
    GateDecision,
    GateDecisionKind,
    Role,
    Severity,
    Stage,
)

GENESIS_HASH = "0" * 64

_SCHEMA = """
CREATE TABLE IF NOT EXISTS audit (
    seq        INTEGER PRIMARY KEY AUTOINCREMENT,
    run_seq    INTEGER NOT NULL,
    run_id     TEXT NOT NULL,
    action     TEXT NOT NULL,
    ts_utc     TEXT NOT NULL,
    event_json TEXT NOT NULL,
    prev_hash  TEXT NOT NULL,
    row_hash   TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS ix_audit_run ON audit (run_id, run_seq);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
"""

#: Names that are not a person. A gate decision must carry a human name (docs/RULES.md rule 4).
NON_HUMAN_NAMES = frozenset(
    {
        "auto",
        "automatic",
        "auto-approve",
        "autoapprove",
        "system",
        "agent",
        "bot",
        "llm",
        "ai",
        "a.i.",
        "a i",
        "mrf",
        "proofline",
        # model and vendor names, our agents' IDs and the gate roles are not people either (review A2-15)
        "gemini",
        "chatgpt",
        "gpt",
        "copilot",
        "discover",
        "document",
        "redevelop",
        "validator",
        "report",
        "model developer",
        "model_developer",
        "independent validator",
        "independent_validator",
        "approver",
    }
)


class Action(StrEnum):
    """Event names shared by the pipeline, the UI and the KPI aggregator."""

    RUN_STARTED = "run.started"  # data: {model_key, mode, cold_reviewer}
    RUN_FINISHED = "run.finished"
    STAGE_STARTED = "stage.started"  # stage=...
    STAGE_FINISHED = "stage.finished"  # stage=..., data: {seconds}
    GATE_DECISION = "gate.decision"  # written only by record_approval()
    GATE_COMMENT = "gate.comment"  # a reviewer's comment in a gate's thread; rationale=text
    EVIDENCE_ADDED = "evidence.added"  # artefact_id=evidence ID, sha256_after=artifact hash
    ARTIFACT_WRITTEN = "artifact.written"  # artefact_id=path, sha256_after
    FACTCHECK = "factcheck.checked"  # data: FactCheckResult.summary()
    LLM_CALL = "llm.call"  # data: LLMCost
    NOTE = "note"


class ApprovalError(ValueError):
    """A gate decision that the contracts (C2, C3) do not allow."""


class GateRoleError(ApprovalError):
    """The role may not sign this gate."""


class SeparationOfDutiesError(ApprovalError):
    """The same person would act on both sides of the G3/G4 separation."""


class AuditEvent(BaseModel):
    """One audit event. ``data`` holds anything else (edit diffs, evidence IDs opened, versions, costs)."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    ts_utc: datetime = Field(default_factory=lambda: datetime.now(UTC))
    run_id: str = Field(min_length=1)
    action: str = Field(min_length=1)
    actor_type: Literal["human", "agent", "system"] = "system"
    actor_name: str | None = None
    role: Role | None = None
    gate: Gate | None = None
    stage: Stage | None = None
    model_id: str | None = None
    thread_id: str | None = None
    artefact_id: str | None = None
    sha256_before: str | None = None
    sha256_after: str | None = None
    seconds_spent: float | None = None
    rationale: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)

    @field_validator("ts_utc")
    @classmethod
    def _utc(cls, v: datetime) -> datetime:
        """Store every timestamp in UTC; a naive timestamp is taken to be UTC already."""
        return v.replace(tzinfo=UTC) if v.tzinfo is None else v.astimezone(UTC)


class AuditRecord(BaseModel):
    seq: int
    run_seq: int
    event: AuditEvent
    prev_hash: str
    row_hash: str

    def flat(self) -> dict[str, Any]:
        """Event fields plus the chain fields: one line of ``audit.jsonl``."""
        return {
            **self.event.model_dump(mode="json"),
            "seq": self.seq,
            "run_seq": self.run_seq,
            "prev_hash": self.prev_hash,
            "row_hash": self.row_hash,
        }


class ChainReport(BaseModel):
    ok: bool
    rows: int
    head: str
    problems: list[str] = Field(default_factory=list)
    first_bad_seq: int | None = None


def canonical_event_json(event: AuditEvent | Mapping[str, Any]) -> str:
    data = event.model_dump(mode="json") if isinstance(event, AuditEvent) else dict(event)
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_row_hash(prev_hash: str, seq: int, run_seq: int, event_json: str) -> str:
    return hashlib.sha256(f"{prev_hash}\n{seq}\n{run_seq}\n{event_json}".encode()).hexdigest()


def normalise_name(name: str | None) -> str:
    return " ".join((name or "").split()).casefold()


def _as_approval(decision: Approval | GateDecision | Mapping[str, Any]) -> Approval:
    if isinstance(decision, Approval):
        return decision
    if isinstance(decision, GateDecision):
        return Approval(**decision.model_dump())
    return Approval.model_validate(dict(decision))


class AuditLog:
    """The audit table. One connection per call, so it is safe to share across threads."""

    def __init__(self, db_path: Path | str | None = None, *, runs_dir: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else config.db_path()
        self.runs_dir = Path(runs_dir) if runs_dir is not None else config.runs_dir()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=30)
        try:
            conn.executescript(_SCHEMA)  # idempotent; executescript manages its own transaction
        finally:
            conn.close()

    # ---------------------------------------------------------------- connection

    @contextmanager
    def _tx(self, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=30, isolation_level=None)
        try:
            conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        finally:
            conn.close()

    # ---------------------------------------------------------------- writing

    def append(self, event: AuditEvent | Mapping[str, Any]) -> AuditRecord:
        """Append one event at the end of the chain (serialised with BEGIN IMMEDIATE)."""
        ev = event if isinstance(event, AuditEvent) else AuditEvent.model_validate(dict(event))
        if ev.action == Action.GATE_DECISION:
            raise ApprovalError("gate decisions must go through record_approval(), which enforces C2/C3")
        with self._tx(immediate=True) as conn:
            return self._insert(conn, ev)

    def _insert(self, conn: sqlite3.Connection, ev: AuditEvent) -> AuditRecord:
        last = conn.execute("SELECT row_hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        prev = last[0] if last else GENESIS_HASH
        seq_row = conn.execute("SELECT seq FROM sqlite_sequence WHERE name = 'audit'").fetchone()
        max_row = conn.execute("SELECT COALESCE(MAX(seq), 0) FROM audit").fetchone()
        seq = max(seq_row[0] if seq_row else 0, max_row[0]) + 1
        run_seq = conn.execute(
            "SELECT COALESCE(MAX(run_seq), 0) + 1 FROM audit WHERE run_id = ?", (ev.run_id,)
        ).fetchone()[0]
        event_json = canonical_event_json(ev)
        row_hash = compute_row_hash(prev, seq, run_seq, event_json)
        conn.execute(
            "INSERT INTO audit (seq, run_seq, run_id, action, ts_utc, event_json, prev_hash, row_hash) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                seq,
                run_seq,
                ev.run_id,
                ev.action,
                ev.ts_utc.astimezone(UTC).isoformat(),
                event_json,
                prev,
                row_hash,
            ),
        )
        return AuditRecord(seq=seq, run_seq=run_seq, event=ev, prev_hash=prev, row_hash=row_hash)

    def _static_checks(self, ap: Approval, findings: Iterable[Finding] | None) -> str:
        """Name, role and G4 checks that need no stored data. Returns the normalised reviewer name."""
        name = normalise_name(ap.reviewer)
        if not name:
            raise ApprovalError(f"{ap.gate.value} needs a named reviewer (C2)")
        if name in NON_HUMAN_NAMES:
            raise ApprovalError(
                f"{ap.reviewer!r} is not a person; agents never approve a gate (docs/RULES.md rule 4)"
            )
        allowed = GATE_ROLES[ap.gate]
        if ap.role not in allowed:
            raise GateRoleError(
                f"role {ap.role.value} cannot sign {ap.gate.value}; allowed: {', '.join(r.value for r in allowed)} (C2)"
            )
        if ap.gate == Gate.G4 and ap.decision == GateDecisionKind.APPROVE and findings is not None:
            blocking = [
                f.id
                for f in findings
                if f.severity in (Severity.CRITICAL, Severity.HIGH) and f.status == "draft"
            ]
            if blocking:
                raise ApprovalError(
                    "G4 cannot be approved while High or Critical findings have no IV disposition: "
                    + ", ".join(blocking)
                )

        return name

    def _sod_check(self, conn: Any, run_id: str, ap: Approval, name: str) -> None:
        """Separation of duties (C2, C3): the G4 reviewer differs from everyone who acted at G3 or as model developer."""
        if ap.gate not in (Gate.G3, Gate.G4):
            return
        g3 = self._approvals(conn, run_id, Gate.G3)
        g4 = self._approvals(conn, run_id, Gate.G4)
        if ap.gate == Gate.G4:
            if not g3:
                raise SeparationOfDutiesError(
                    f"run {run_id}: G4 needs a recorded G3 decision first, so the reviewer names can be "
                    "compared (C2, C3)"
                )
            developers = g3 + [a for a in self._approvals(conn, run_id, None) if a.role == Role.MD]
            clash = [a.reviewer for a in developers if normalise_name(a.reviewer) == name]
        else:
            clash = [a.reviewer for a in g4 if normalise_name(a.reviewer) == name]
        if clash:
            raise SeparationOfDutiesError(
                f"run {run_id}: {ap.reviewer!r} already acted at "
                f"{'G3 or as model developer' if ap.gate == Gate.G4 else 'G4'}; the G4 reviewer must differ from "
                "the G3 reviewer and every model developer (C2, C3)"
            )

    def check_approval(
        self,
        run_id: str,
        approval: Approval | GateDecision | Mapping[str, Any],
        *,
        findings: Iterable[Finding] | None = None,
    ) -> None:
        """Every rule record_approval enforces, without writing: the gate calls it before recording anything, so a
        refused sign-off asks again instead of leaving the gate stuck (review A2-06)."""
        ap = _as_approval(approval)
        name = self._static_checks(ap, findings)
        with self._tx() as conn:
            self._sod_check(conn, run_id, ap, name)

    def record_approval(
        self,
        run_id: str,
        approval: Approval | GateDecision | Mapping[str, Any],
        *,
        findings: Iterable[Finding] | None = None,
        model_id: str | None = None,
        thread_id: str | None = None,
        stage: Stage | None = None,
    ) -> AuditRecord:
        """Record a named gate decision after enforcing C2/C3. Raises ``ApprovalError`` and records nothing
        if the decision is not allowed."""
        ap = _as_approval(approval)
        name = self._static_checks(ap, findings)
        event = AuditEvent(
            run_id=run_id,
            ts_utc=ap.timestamp,
            action=Action.GATE_DECISION,
            actor_type="system"
            if ap.scripted
            else "human",  # a fixture replay is not a human act (review A1-14)
            actor_name=" ".join(ap.reviewer.split()),
            role=ap.role,
            gate=ap.gate,
            stage=stage,
            model_id=model_id,
            thread_id=thread_id,
            sha256_after=ap.artifact_sha256,
            seconds_spent=ap.seconds_spent,
            rationale=ap.comment or None,
            data={
                "decision": ap.decision.value,
                "edit_diff": ap.edits,
                "approval": ap.model_dump(mode="json"),
            },
        )
        with self._tx(immediate=True) as conn:  # checks and insert in one write transaction
            self._sod_check(conn, run_id, ap, name)
            return self._insert(conn, event)

    # ---------------------------------------------------------------- reading

    def records(
        self, run_id: str | None = None, *, action: str | None = None, gate: Gate | str | None = None
    ) -> list[AuditRecord]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT seq, run_seq, event_json, prev_hash, row_hash FROM audit "
                "WHERE (? IS NULL OR run_id = ?) AND (? IS NULL OR action = ?) ORDER BY seq",
                (run_id, run_id, action, action),
            ).fetchall()
        out = [_row_to_record(r) for r in rows]
        if gate is not None:
            out = [r for r in out if r.event.gate == Gate(gate)]
        return out

    def approvals(self, run_id: str, gate: Gate | str | None = None) -> list[Approval]:
        with self._tx() as conn:
            return self._approvals(conn, run_id, Gate(gate) if gate is not None else None)

    @staticmethod
    def _approvals(conn: sqlite3.Connection, run_id: str, gate: Gate | None) -> list[Approval]:
        rows = conn.execute(
            "SELECT event_json FROM audit WHERE run_id = ? AND action = ? ORDER BY seq",
            (run_id, Action.GATE_DECISION.value),
        ).fetchall()
        out = [Approval.model_validate(json.loads(r[0])["data"]["approval"]) for r in rows]
        return [a for a in out if gate is None or a.gate == gate]

    def approvals_by_run(self) -> dict[str, list[Approval]]:
        """Every run's sign-offs, in order, from one query."""
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT run_id, event_json FROM audit WHERE action = ? ORDER BY seq",
                (Action.GATE_DECISION.value,),
            ).fetchall()
        out: dict[str, list[Approval]] = {}
        for run_id, event in rows:
            out.setdefault(run_id, []).append(Approval.model_validate(json.loads(event)["data"]["approval"]))
        return out

    def gate_status(self, run_id: str, gate: Gate | str) -> dict[Role, GateDecisionKind | None]:
        """The latest decision per required role at a gate (None if that role has not decided)."""
        g = Gate(gate)
        status: dict[Role, GateDecisionKind | None] = {r: None for r in GATE_ROLES[g]}
        for a in self.approvals(run_id, g):
            status[a.role] = a.decision
        return status

    def gate_signed(self, run_id: str, gate: Gate | str) -> bool:
        """True when every role the gate needs (G1: MD and IV) has approved as its latest decision."""
        return all(d == GateDecisionKind.APPROVE for d in self.gate_status(run_id, gate).values())

    def head(self) -> tuple[int, str]:
        """(last seq, last row hash): record it outside the database to detect truncation later."""
        with self._tx() as conn:
            row = conn.execute("SELECT seq, row_hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        return (row[0], row[1]) if row else (0, GENESIS_HASH)

    def verify_chain(self, expected_head: str | None = None) -> ChainReport:
        """Recompute every hash and link. Reports changed, deleted, inserted or reordered rows."""
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT seq, run_seq, run_id, action, ts_utc, event_json, prev_hash, row_hash FROM audit ORDER BY seq"
            ).fetchall()
        problems: list[str] = []
        first_bad: int | None = None
        prev = GENESIS_HASH
        run_counts: dict[str, int] = {}

        def bad(seq: int, msg: str) -> None:
            nonlocal first_bad
            problems.append(f"seq {seq}: {msg}")
            if first_bad is None:
                first_bad = seq

        for i, (seq, run_seq, run_id, action, ts, event_json, prev_hash, row_hash) in enumerate(
            rows, start=1
        ):
            if seq != i:
                bad(seq, f"sequence gap (expected seq {i}): rows were deleted")
            if prev_hash != prev:
                bad(
                    seq, "prev_hash does not match the previous row: a row was deleted, inserted or reordered"
                )
            if compute_row_hash(prev_hash, seq, run_seq, event_json) != row_hash:
                bad(seq, "row_hash does not match the row content: the row was changed")
            try:
                ev = json.loads(event_json)
                cols_ok = ev.get("run_id") == run_id and ev.get("action") == action
                ts_ok = datetime.fromisoformat(ev["ts_utc"].replace("Z", "+00:00")) == datetime.fromisoformat(
                    ts
                )
                if not (cols_ok and ts_ok):
                    bad(seq, "indexed columns differ from the hashed event")
            except (ValueError, KeyError, TypeError):
                bad(seq, "event JSON is unreadable")
            run_counts[run_id] = run_counts.get(run_id, 0) + 1
            if run_seq != run_counts[run_id]:
                bad(seq, f"run_seq gap for run {run_id}")
            prev = row_hash
        if expected_head is not None and prev != expected_head:
            problems.append(
                "head hash differs from the recorded anchor: rows were removed from the end or rewritten"
            )
        return ChainReport(
            ok=not problems, rows=len(rows), head=prev, problems=problems, first_bad_seq=first_bad
        )

    # ---------------------------------------------------------------- export

    def export_jsonl(self, run_id: str, path: Path | str | None = None) -> Path:
        """Write ``runs/<run_id>/audit.jsonl``: one flat JSON object per event, in chain order."""
        out = Path(path) if path is not None else self.runs_dir / run_id / "audit.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w") as fh:
            for rec in self.records(run_id):
                fh.write(json.dumps(rec.flat(), sort_keys=True, ensure_ascii=False) + "\n")
        return out


def _row_to_record(row: tuple[Any, ...]) -> AuditRecord:
    seq, run_seq, event_json, prev_hash, row_hash = row
    return AuditRecord(
        seq=seq,
        run_seq=run_seq,
        event=AuditEvent.model_validate(json.loads(event_json)),
        prev_hash=prev_hash,
        row_hash=row_hash,
    )


_CHAIN_FIELDS = ("seq", "run_seq", "prev_hash", "row_hash")


def load_jsonl(path: Path | str) -> list[AuditRecord]:
    """Read an exported ``audit.jsonl`` back into records."""
    out = []
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        flat = json.loads(line)
        event = {k: v for k, v in flat.items() if k not in _CHAIN_FIELDS}
        out.append(
            AuditRecord(
                seq=flat["seq"],
                run_seq=flat["run_seq"],
                event=AuditEvent.model_validate(event),
                prev_hash=flat["prev_hash"],
                row_hash=flat["row_hash"],
            )
        )
    return out


def verify_jsonl(path: Path | str) -> ChainReport:
    """Check an exported run file on its own: every row hash, and run_seq running 1, 2, 3, ... without gaps.

    The links between consecutive lines cannot be checked here (other runs' rows sit between them in the
    table); ``AuditLog.verify_chain()`` checks those.
    """
    problems: list[str] = []
    first_bad: int | None = None
    last_seq = 0
    head = GENESIS_HASH
    lines = [ln for ln in Path(path).read_text().splitlines() if ln.strip()]
    for i, line in enumerate(lines, start=1):
        flat = json.loads(line)
        event = {k: v for k, v in flat.items() if k not in _CHAIN_FIELDS}
        seq = flat.get("seq", -1)
        msgs = []
        if (
            compute_row_hash(flat["prev_hash"], seq, flat["run_seq"], canonical_event_json(event))
            != flat["row_hash"]
        ):
            msgs.append("row_hash does not match the row content")
        if flat["run_seq"] != i:
            msgs.append(f"run_seq gap (expected {i}): an event is missing")
        if seq <= last_seq:
            msgs.append("seq is not increasing")
        for m in msgs:
            problems.append(f"seq {seq}: {m}")
        if msgs and first_bad is None:
            first_bad = seq
        last_seq = max(last_seq, seq)
        head = flat["row_hash"]
    return ChainReport(
        ok=not problems, rows=len(lines), head=head, problems=problems, first_bad_seq=first_bad
    )
