// Typed client for the Proofline API (src/mrf/api/app.py).

export type Rag = 'Red' | 'Amber' | 'Green' | 'N/A'
export type GateId = 'G1' | 'G2' | 'G3' | 'G4' | 'G5'

export interface Component {
  name: string
  rag: Rag
  detail: string
}

export interface Provenance {
  origin: string
  source?: string | null
  licence?: string | null
  url?: string | null
  dataset?: string | null
}

export interface Health {
  provenance?: Provenance
  model_key: string
  name: string
  language: string
  tier: number | null
  overall: Rag
  components: Component[]
  latest_run: string | null
  validated_run: string | null
  pending_gate: GateId | null
  waiting_on: string[]
  escalated: boolean
  next_due: string | null
  last_reviewed: string | null
  coverage: string | null
  model_type: string | null
  category: string | null
  owner: string | null
  assigned: Record<string, string>
  demo: boolean
  description: string | null
  sources: Source[]
  remediation: Remediation | null
  findings: { high: number; medium: number } | null
  opinion: string | null
}

export interface Snippet {
  side: 'doc' | 'code'
  path: string
  hits: [number, number][]
  first: number
  lines: string[]
  labels: string[]
}

export interface ParityCell {
  passed: boolean
  metric: string
  n_mismatch: number | null
  n_compared: number | null
  max_abs_diff: string | null
  tolerance: string | null
  evidence_id: string | null
}

export interface EdgeCase {
  transformation: string
  case: string
  legacy: string | null
  port: string | null
  match: boolean
  verified: boolean
  cause: string | null
}

export interface ParityView {
  run_id: string
  label: string
  status: string
  levels: string[]
  rows: { key: string; label: string; cells: Record<string, ParityCell> }[]
  rerun: { status: string; isolation: string; max_abs_p_diff: string | null; evidence_id: string | null } | null
  diagnosis: {
    gotcha: string
    confidence: number
    explanation: string
    agent: string | null
    reversed: number | null
    compared: number | null
    evidence_id: string | null
  } | null
  diff: string | null
  edge: {
    status: string
    engine: string
    n_match: number
    n_cases: number
    n_not_verified: number | null
    cases: EdgeCase[]
    evidence_id: string | null
  } | null
  sign_off: { reviewer: string; comment: string | null; scripted: boolean | null } | null
}

export interface Proof {
  commit: string | null
  tests: { id: string; title: string; about: string; why: string; rows: TestRow[] }[]
  values: { ref: string; title: string; display: unknown }[]
  snippets: Snippet[]
}

export interface IssueDraft {
  title: string
  body: string
}

export interface Remediation {
  total: number
  open: number
  issue: number
  proposed: number
  merged: number
  closed: number
  ready: boolean
  issue_url: string | null
}

export interface ThreadEntry {
  kind: 'comment' | 'approve' | 'reject'
  gate: GateId
  author: string
  role: string | null
  text: string | null
  at: string | null
  held?: boolean
  scripted?: boolean
}

export interface Metrics {
  stage_hours: Record<GateId, number | null>
  approve_rate: number | null
  gates_signed: number
  coverage: number | null
  coverage_models: number
  fix_days: number | null
  fixes: number
  cycle_days: number | null
  reviews: number
  includes_demo: boolean
  cycle_trend: { released: string; days: number; stages: Partial<Record<GateId, number>> }[]
  review_target_days: number | null
}

export interface Repo {
  connected: boolean
  name: string | null
  registry: string
  settings_hash: string | null
  llm_mode: string
  has_gemini_key: boolean
}

export interface RunSummary {
  run_id: string
  model_key: string
  model_name: string
  mode: string
  started_at: string
  status: string
  opinion: string | null
  scripted: boolean
  gate: GateId | null
  roles: string[]
  escalated: boolean
  assigned: Record<string, string>
  owner: string | null
}

export interface Drift {
  id: string
  category: string
  doc_says: string
  code_does: string
  severity: string
  found_by?: 'rule' | 'agent' | 'both'
  evidence_ids: string[]
}

/** A finding in plain words: the test it came from, or what the document and the code disagree on. */
export interface Plain {
  title: string
  count?: number
  doc_says?: string
  code_does?: string
}

export interface Finding {
  id: string
  plain?: Plain | null
  severity: string
  title: string
  description: string
  recommendation: string
  status: string
  edited_by?: string | null
  evidence_ids: string[]
  remediation?: { status: string; issue: string | null; pr: string | null } | null
}

export type Source = 'git' | 'mlflow'

export interface RegistryVersion {
  version: string
  created: string
  commit: string | null
  run_id: string | null
  opinion: string | null
  validated: boolean
  in_use: boolean
  gini: number | null
  psi: number | null
  psi_rag: Rag | null
  flags?: ('changed' | 'unvalidated')[]
}

export interface TestRow {
  name: string
  label?: string
  note?: string | null
  why_rating?: string | null
  split: string | null
  value: string | null
  ci: [string, string] | null
  target: string | null
  rag: Rag
  evidence_id: string | null
  excluded: string | null
}

export interface ValidationTest {
  id: string
  title: string
  about: string
  why: string
  rag: Rag
  finding: { id: string; severity: string; status: string | null } | null
  rows: TestRow[]
  history: { run_id: string; started_at: string; rag: Rag; value: string | null; name: string }[]
}

export interface RegisteredModel {
  name: string
  title: string
  key: string | null
  versions: RegistryVersion[]
}

export interface Sources {
  git: { connected: boolean; path: string | null; name: string; remote: string | null; models: number }
  registry: { connected: boolean; uri: string; kind: string; models: number }
}

export interface ThresholdOverride {
  metric: string
  green: string
  amber: string
  decision: string
  reason: string
}

export interface RepoSettings {
  version: number
  name: string
  llm: Record<string, string>
  thresholds: ThresholdOverride[]
  revalidation_months: Record<string, number>
  due_soon_days: number
  review_target_days: number | null
  rules: { drift_severity: Record<string, string> }
}

export interface SettingsForm {
  settings: RepoSettings
  hash: string | null
  options: {
    llm: Record<string, string>
    models: string[]
    metrics: { key: string; green: string; amber: string }[]
    drift_categories: string[]
    severities: string[]
  }
}

export interface ModelDetail {
  provenance?: Provenance
  key: string
  name: string
  inventory_id: string | null
  language: string
  claimed: Record<string, unknown>
  health: Health
  inventory: Record<string, unknown> | null
  drift: Drift[]
  findings: Finding[]
  runs: RunSummary[]
  git_commit: string | null
  registry: RegistryVersion[]
  owner: string | null
  drift_run?: string | null
}

export type GateItem = string | { file: string; label: string }

export interface GatePayload {
  gate: GateId
  roles: string[]
  title: string
  summary: string
  summary_source?: string
  items: GateItem[]
  item_sources: string[]
  warnings: string[]
  evidence: string[]
  notice?: string
  error?: string
  findings?: { id: string; severity: string; title: string; description: string; recommendation: string; plain?: Plain | null }[]
  opinions?: string[]
  allowed_opinions?: string[]
}

export interface Approval {
  gate: GateId
  role: string
  reviewer: string
  decision: 'approve' | 'reject'
  comment: string
  scripted: boolean
}

export interface RunState {
  run_id: string
  model_key: string
  model_name: string | null
  mode: string
  started_at: string
  scripted: boolean
  status: string
  gate: GatePayload | null
  history: GatePayload[]
  assigned?: Record<string, string>
  owner?: string | null
  approvals: Approval[]
  thread?: ThreadEntry[]
  pending?: { gate: GateId; role: string; reviewer: string; decision: string; comment: string | null }[]
  opinion: string | null
  files: string[]
  /** the monitoring breach that opened the review; absent when a person started it */
  trigger?: { label: string; metric: string; month: string; value: number; simulated: boolean } | null
  /** the person who started it by hand */
  started_by?: string | null
  notice?: string | null
}

export interface TrendPoint {
  month: string
  value: number
  ci: [number | null, number | null]
  rag: Rag
}

export interface ModelTrends {
  model_key: string
  name: string
  simulated: boolean
  how: string
  months: string[]
  series: Record<string, TrendPoint[]>
  bands: Record<string, { green: [number | null, number | null]; amber: [number | null, number | null] }>
  breach: (TrendPoint & { metric: string; label: string }) | null
  revalidation: string | null
  /** the opinion of the re-validation, once released: the breach is closed */
  revalidated?: string | null
}

export interface PortfolioMonth {
  month: string
  green: number
  amber: number
  red: number
  /** share of monitored models with no Red metric */
  within: number | null
  breaches: string[]
}

export interface WorkspaceInfo {
  demo: boolean
  ready?: boolean
  live_left?: number
  live_per_workspace?: number
  daily_left?: number
}

export interface Decision {
  gate: GateId
  role: string
  reviewer: string
  decision: 'approve' | 'reject'
  comment: string
  edits: Record<string, unknown>
  seconds_spent?: number
}

export interface Evidence {
  id: string
  ref: string
  type: string
  title: string
  display: string | null
  source: string
  produced_by: string
}

export type Role = 'model_developer' | 'independent_validator' | 'approver'

export interface Person {
  name: string
  roles: Role[]
}

export interface Rule {
  role: Role
  person: string
  gate: GateId | null
  model_key: string | null
  tier: number | null
  language: string | null
}

export interface Team {
  people: Person[]
  owners: Record<string, string>
  rules: Rule[]
}

export interface ContextFile {
  path: string
  exists: boolean
  text: string
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${res.status})`)
  }
  return res.json() as Promise<T>
}

const send = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) })

export const api = {
  repo: () => call<Repo>('/repo'),
  portfolio: () => call<Health[]>('/portfolio'),
  metrics: () => call<Metrics>('/metrics'),
  impact: () => call<{ business_case: unknown; kpis: unknown }>('/impact'),
  monitoring: (model?: string) =>
    call<{ measured_at: string; models: ModelTrends[]; portfolio: PortfolioMonth[] }>(`/monitoring${model ? `?model=${model}` : ''}`),
  remediationDraft: (key: string) => call<IssueDraft>(`/models/${key}/remediation/draft`),
  openRemediation: (key: string, issue: IssueDraft) => call<{ issue: number }>(`/models/${key}/remediation`, send('POST', issue)),
  syncRemediation: () => call<{ changed: number }>('/remediation/sync', { method: 'POST' }),
  comment: (id: string, body: { gate: GateId; author: string; text: string; role?: string }) =>
    call<ThreadEntry[]>(`/runs/${id}/comments`, send('POST', body)),
  model: (key: string) => call<ModelDetail>(`/models/${key}`),
  runs: () => call<RunSummary[]>('/runs'),
  run: (id: string) => call<RunState>(`/runs/${id}`),
  startRun: (model_key: string, mode: string) =>
    call<RunState>('/runs', send('POST', { model_key, mode, started_by: localStorage.getItem('proofline.me') ?? '' })),
  workspace: () => call<WorkspaceInfo>('/workspace'),
  newWorkspace: () => call<WorkspaceInfo>('/workspace', send('POST', {})),
  resetWorkspace: () => call<WorkspaceInfo>('/workspace/reset', send('POST', {})),
  decide: (id: string, decisions: Decision[]) =>
    call<RunState>(`/runs/${id}/decisions`, send('POST', { decisions })),
  retry: (id: string) => call<RunState>(`/runs/${id}/retry`, { method: 'POST' }),
  evidence: (id: string) => call<Evidence[]>(`/runs/${id}/evidence`),
  proof: (id: string, finding: string) => call<Proof>(`/runs/${id}/findings/${finding}/proof`),
  parity: (id: string) => call<ParityView>(`/runs/${id}/parity`),
  data: <T,>(id: string, name: string) => call<T>(`/runs/${id}/data/${name}`),
  fileUrl: (id: string, name: string) => `/api/runs/${id}/files/${name}`,
  settings: () => call<{ text: string; hash: string | null }>('/settings'),
  saveSettings: (text: string) => call<{ text: string; hash: string | null }>('/settings', send('PUT', { text })),
  context: () => call<ContextFile[]>('/context'),
  saveContext: (path: string, text: string) =>
    call<{ path: string; exists: boolean }>('/context', send('PUT', { path, text })),
  modelNotes: (key: string) => call<{ text: string }>(`/models/${key}/context`),
  saveModelNotes: (key: string, text: string) => call<{ exists: boolean }>(`/models/${key}/context`, send('PUT', { text })),
  team: () => call<Team>('/team'),
  saveTeam: (team: Team) => call<Team>('/team', send('PUT', team)),
  /** Save one part of the team on top of the latest saved version, so two pages never overwrite each other. */
  saveTeamPart: async (part: Partial<Team>) => call<Team>('/team', send('PUT', { ...(await call<Team>('/team')), ...part })),
  setOwner: (key: string, owner: string | null) =>
    call<{ owner: string | null }>(`/models/${key}/owner`, send('PUT', { owner })),
  tests: (key: string) => call<{ run_id: string | null; tests: ValidationTest[] }>(`/models/${key}/tests`),
  sources: () => call<Sources>('/sources'),
  saveSource: (kind: 'git' | 'mlflow', value: string | null) => call<Sources>('/sources', send('PUT', { kind, value })),
  settingsForm: () => call<SettingsForm>('/settings/form'),
  /** Save some settings on top of the latest saved file, so the Stages and Schedule tabs never overwrite each other. */
  saveSettingsPart: async (part: Partial<RepoSettings>) =>
    call<SettingsForm>('/settings/form', send('PUT', { ...(await call<SettingsForm>('/settings/form')).settings, ...part })),
  registry: () => call<RegisteredModel[]>('/registry'),
}
