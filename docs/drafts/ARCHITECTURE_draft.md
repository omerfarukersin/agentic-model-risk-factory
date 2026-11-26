# Proofline · Architecture

Updated 15 Nov 2026 for the submission pack. The labels are checked against the code by
`tests/test_docs_consistency.py`.

```mermaid
flowchart TB
  subgraph IN["Model repo in Git (untrusted data)"]
    code["Code: SAS / R / Python"]
    data["Public data<br/>(hash-checked)"]
    olddoc["Old document +<br/>data dictionary"]
    cfg["proofline.yaml, model.yaml,<br/>context notes"]
  end

  subgraph FACTORY["Proofline factory (LangGraph pipeline, SQLite checkpoints)"]
    direction TB
    D["1 · Discover<br/>extractors + tiering rule"]
    G1{{"G1 · developer + validator<br/>(two different people)"}}
    DOC["2 · Document<br/>doc numbers as evidence,<br/>drift by rule + agent"]
    G2{{"G2 · developer"}}
    RED["3 · Redevelop<br/>SAS or R literal port → parity L0–L4<br/>→ detector → fix; held-out + edge cases"]
    G3{{"G3 · developer"}}
    VAL["4 · Validate<br/>metric tests, fairness,<br/>sensitivity, finding rules"]
    G4{{"G4 · independent validator<br/>(never a G3 signer or developer)"}}
    REP["5 · Report<br/>SS1/23 coverage, tables"]
    G5{{"G5 · approver"}}
    D --> G1 --> DOC --> G2 --> RED --> G3 --> VAL --> G4 --> REP --> G5
  end

  subgraph CORE["Deterministic core"]
    EV[("Evidence store<br/>every number + source")]
    FC["Fact-checker<br/>blocks typed numbers"]
    SB["Sandbox<br/>runs generated code"]
    AUD[("Hash-chained<br/>audit log")]
  end

  subgraph LLM["LLM agents (Gemini API, configured pins; words only, placeholders for numbers)"]
    A1["Discover agent · 3.5-flash-lite"]
    A2["Document agent · 3.5-flash"]
    A3["Redevelop agent · 3.5-flash"]
    A4["Validator agent · 3.8-flash<br/>behind an information barrier"]
    A5["Report writer · 3.5-flash"]
  end

  subgraph AROUND["Around the pipeline"]
    MON["Monitoring<br/>monthly PSI, Gini, A/E<br/>(simulated batches)"]
    REG[("MLflow registry<br/>versions in use")]
    TEAM[("Team<br/>people, roles, assignment")]
    GH["GitHub issue<br/>listing the conditions"]
  end

  IN --> D
  D -.-> A1
  DOC -.-> A2
  RED -.-> A3
  VAL -.-> A4
  REP -.-> A5
  RED --> SB
  FACTORY <--> EV
  A1 & A2 & A3 & A4 & A5 -.-> FC
  G1 & G2 & G3 & G4 & G5 --> AUD
  MON -- "Red month opens a review" --> D
  TEAM -.-> G1
  G5 --> OUT["Validation report + model document<br/>(footnoted to evidence)"]
  G5 --> REG
  OUT --> GH
```

**How to read it.**
- **Stages.** Each stage is code first and makes every number it uses evidence. Document compares the old
  document with the code by rule (tier, cut-off, inputs, adjustments, overrides), merges the agent's drift items,
  and tags each one Rule, Agent or both.
- **Agents.** The LLM agents (dotted lines) only write prose, with `{{E:…}}` placeholders that code fills in. The
  fact-checker refuses text that types a number, in digits or as number words from "three" up (dates, years and
  identifiers are allowed).
- **Models.** The labels are the pins in `config/llm.yaml`. When a model is overloaded or out of quota, the gateway
  falls back along a fixed chain and records the model that actually answered;
  `tests/fixtures/llm_cache/MANIFEST.yaml` lists every recorded answer's model.
- **What agents receive.** Code, documents, schemas and aggregates computed by the metric code; never data rows. An
  outbound ledger records the types and sizes of what each call sent, never the content.
- **Rebuilds.** Deterministic code writes the Python port, never an agent: a SAS porter (M1) and a base-R porter
  (M2). When parity fails, a detector names the cause from a catalogue, and a person approves the fix at G3.
- **Gates.** Each gate is a named person's sign-off, recorded in the audit log. Code refuses one person in both G1
  roles, refuses any G3 signer or model developer at G4, and never lets the opinion be more lenient than the floor
  it computes from the confirmed findings.
- **Around the pipeline.** Monitoring rates monthly PSI, Gini and actual-to-expected against the thresholds approved
  at G1; the first Red month writes an audit event and opens a re-validation review. The team's rules suggest who
  signs each gate (advisory, never a signature). When G5 releases a report whose opinion is not "not fit", the
  version gets the alias `validated` in the MLflow registry; the conditions become one GitHub issue per review.
- **Where it runs.** A FastAPI service with a React app. The public demo runs on Azure Container Apps, with one
  private workspace per visitor on Azure Files; reviews replay the recorded answers, and a few live reviews per
  visitor call Gemini under a daily cap.
- **Replay.** The recorded answers for M1, M2, M3 and M9 replay offline: the demo, CI and judges need no API key.
