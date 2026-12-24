import { API_BASE } from './config'
import { requestJson as request } from './http'

export interface SourceEntry {
  id: string
  project_id: string
  input_type: string
  original_text: string | null
  captured_at: string
  reported_time_text: string | null
  updated_at: string
  revision: number
  analysis_status?: 'unprocessed' | 'pending' | 'partially_confirmed' | 'confirmed' | 'reviewed'
  generated_record_count?: number
  pending_candidate_count?: number
  confirmed_candidate_count?: number
  ignored_candidate_count?: number
}

export interface AttachmentEntry {
  id: string
  original_filename: string
  media_type: string
  size_bytes: number
}

export interface SourceDetail extends SourceEntry {
  attachments: AttachmentEntry[]
}

export interface DomainRecord {
  version?: number
  due_date?: string | null
  search_matches?: SearchMatch[]
  topic_ids?: string[]
  id: string
  record_type: string
  title: string
  status: string
  created_at?: string
  description: string | null
  related_record_ids?: string[]
  archived_at: string | null
  source_refs: Array<{
    source_id: string
    evidence_excerpt: string | null
    source_revision: number
    needs_review: boolean
  }>
  [key: string]: unknown
}

export interface ProjectionRecord extends DomainRecord {
  occurred_date: string | null
  original_time_text: string | null
  created_at: string
  space_ids: string[]
  spaces: Array<{ id: string; name: string }>
  material_ids: string[]
  materials: Array<{ id: string; name: string }>
  participant_ids: string[]
  participants: Array<{ id: string; name: string }>
  stage_id?: string | null
  attachment_ids: string[]
  amount_minor?: number
  currency?: string
  direction?: 'expense' | 'refund' | 'income'
  vendor_id?: string | null
  vendor?: { id: string; name: string } | null
  refund_minor?: number
  refund_of_record_id?: string | null
  refunded_minor?: number
  refundable_minor?: number
  refund_state?: 'none' | 'partial' | 'full'
  phenomenon?: string
  severity?: string | null
  handling_plan?: string | null
  promised_date?: string | null
  actual_result?: string | null
  completed_at?: string | null
  stage?: { id: string; name: string } | null
}

export interface DistributionItem {
  key: string
  label: string
  value: number
}

export interface BaseAnalytics {
  total: number
  unknown_date_count: number
  status_distribution: DistributionItem[]
  type_distribution: DistributionItem[]
  time_trend: DistributionItem[]
}

export interface TimelineResponse {
  groups: Array<{
    date_key: string
    label: string
    items: Array<{ record: ProjectionRecord; related_records: ProjectionRecord[] }>
  }>
  total: number
  analytics: BaseAnalytics
}

export interface LedgerResponse {
  totals: {
    expense_minor: number
    refund_minor: number
    income_minor: number
    net_expense_minor: number
  }
  ledger_entries: ProjectionRecord[]
  analytics: {
    money_trend: Array<{
      key: string; label: string; expense_minor: number; refund_minor: number; income_minor: number
    }>
    payment_composition: DistributionItem[]
    vendor_distribution: DistributionItem[]
  }
}

export interface LedgerQueryResponse extends Pick<LedgerResponse, 'totals' | 'ledger_entries'> {
  metric: 'all' | 'expense' | 'refund' | 'income' | 'net_expense'
  sort: 'date_desc' | 'date_asc' | 'amount_desc' | 'amount_asc'
  limit: number | null
  matched_count: number
  scope: {
    date_from: string | null
    date_to: string | null
    vendor_name: string | null
    space_name: string | null
    stage_name: string | null
    keyword: string | null
    amount_min_minor: number | null
    amount_max_minor: number | null
  }
}

export interface IssueBoardResponse {
  columns: Array<{ status: string; label: string; items: ProjectionRecord[] }>
  total: number
  analytics: {
    status_distribution: DistributionItem[]
    space_distribution: DistributionItem[]
    severity_distribution: DistributionItem[]
  }
}

export interface SpaceArchiveResponse {
  space: SpaceEntry
  breadcrumbs: Array<{ id: string; name: string }>
  children: SpaceEntry[]
  descendant_ids: string[]
  summary: {
    record_count: number
    unclosed_issue_count: number
    measurement_count: number
    material_count: number
  }
  records_by_type: Record<string, ProjectionRecord[]>
  materials: Array<{ id: string; name: string }>
  analytics: {
    type_distribution: DistributionItem[]
    issue_status_distribution: DistributionItem[]
    expense_minor: number
    refund_minor: number
    income_minor: number
    net_expense_minor: number
  }
}

export interface OverviewResponse {
  as_of_date: string
  horizon_date: string
  summary: { open_issue_count: number; open_research_count: number; overdue_count: number; upcoming_count: number }
  open_issues: ProjectionRecord[]
  open_research: ProjectionRecord[]
  overdue: ProjectionRecord[]
  upcoming: ProjectionRecord[]
  recent_records: ProjectionRecord[]
  stage_distribution: DistributionItem[]
}

export interface RecordsAnalyticsResponse {
  summary: BaseAnalytics
  specific: {
    dimension?: string
    distribution?: DistributionItem[]
    unit_distribution?: DistributionItem[]
    stage_distribution?: DistributionItem[]
    space_distribution?: DistributionItem[]
    overdue_count?: number
  }
  records: ProjectionRecord[]
}

export interface AiAnalyticsOverview {
  range: string
  summary: {
    request_count: number; success_rate: number; fallback_rate: number
    average_duration_ms: number; p95_duration_ms: number
    total_tokens: number; token_request_count: number
  }
  trend: Array<{
    key: string; label: string; requests: number; successes: number; fallbacks: number
    average_duration_ms: number; total_tokens: number
  }>
  engine_distribution: DistributionItem[]
  error_distribution: DistributionItem[]
}

export interface AiAnalyticsRun {
  request_id: string
  started_at: string
  requested_engine: string
  final_engine: string
  final_model: string | null
  status: 'succeeded' | 'failed'
  fallback: boolean
  fallback_reason: string | null
  duration_ms: number
  total_tokens: number | null
  error_code: string | null
  error_summary: string | null
}

export interface AiAnalyticsRunsResponse {
  items: AiAnalyticsRun[]
  total: number
  limit: number
  offset: number
}

export interface SearchMatch { kind: string; id: string; excerpt: string }
export interface SearchResponse {
  query: string | null
  counts: Record<string, number>
  groups: {
    sources: Array<{ id: string; original_text: string | null; captured_at: string }>
    records: ProjectionRecord[]
    materials: NamedEntity[]
    vendors: NamedEntity[]
    spaces: SpaceEntry[]
    topics?: Array<{ id: string; name: string; status: string; goal?: string | null; current_situation?: string | null; search_matches?: SearchMatch[] }>
    pitfalls?: Array<PitfallEntry & { search_matches?: SearchMatch[] }>
  }
  limit: number
  offset: number
}

export interface AuditEntry {
  id: number
  timestamp: string
  action: string
  target_table: string
  target_id: string
}

export interface SpaceEntry {
  id: string
  name: string
  kind: string
  parent_id: string | null
  [key: string]: unknown
}

export interface NamedEntity {
  id: string
  name: string
  [key: string]: unknown
}

export interface RecordRelation {
  id: string
  from_record_id: string
  to_record_id: string
  relation_type: string
}

export interface LocalSuggestion {
  key: string
  record_type: string
  type_label: string
  summary: string
  evidence?: string
  certainty: 'explicit' | 'likely' | 'uncertain'
  certainty_label: string
  selected_by_default: boolean
  payload: Record<string, unknown>
  missing_fields: string[]
  confirmed_record_id?: string | null
}

export type CandidateCertainty =
  | 'explicit'
  | 'inferred'
  | 'calculated'
  | 'uncertain'
  | 'missing'

export interface CandidateSuggestion extends Omit<LocalSuggestion, 'certainty'> {
  evidence_validation?: 'valid' | 'invalid'
  certainty: CandidateCertainty
  review_state: 'active' | 'deferred' | 'confirmed'
  deferred_at: string | null
  confirmed_record_id: string | null
}

export interface CandidateBundle {
  source_text?: string
  id: string
  source_id: string
  source_revision: number
  extraction_run_id: string
  request_id: string
  requested_engine: 'auto' | 'ai' | 'mimo' | 'deepseek' | 'local'
  engine: string
  fallback_reason: string | null
  fallback_message?: string | null
  status: 'pending' | 'partially_confirmed' | 'confirmed' | 'reviewed' | 'superseded'
  version: number
  created_at: string
  updated_at: string
  suggestions: CandidateSuggestion[]
  relations: Array<{ from_key: string; to_key: string; relation_type: string }>
  warnings: string[]
}

export interface SourceDeletionImpact {
  source_id: string
  attachments: number
  candidate_bundles: number
  extraction_runs: number
  exclusive_records: number
  shared_records: number
  affected_relations: number
}

export interface SourceDeletionResult extends SourceDeletionImpact {
  deleted_physical_files: number
  file_cleanup_warnings: string[]
}

export interface PitfallResolution {
  id: string
  pitfall_id: string
  resolved_date: string
  content: string
  created_at: string
  updated_at: string
}

export interface PitfallEntry {
  topic_ids?: string[]
  id: string
  occurred_date: string
  description: string
  status: 'unresolved' | 'resolved'
  resolutions: PitfallResolution[]
  created_at: string
  updated_at: string
}

export interface PitfallListResponse {
  items: PitfallEntry[]
  summary: { total: number; unresolved: number; resolved: number }
}

export interface PitfallAIAnalysis {
  summary: string
  recurring_patterns: string[]
  approaches: string[]
  unresolved_items: string[]
  prevention_advice: string[]
  provider: string
  model: string
  generated_at: string
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  return request<T>(url.startsWith(API_BASE) ? url.slice(API_BASE.length) : url, init)
}

export const listSources = () => requestJson<SourceEntry[]>(`${API_BASE}/sources`)
export const updateSource = (
  id: string,
  payload: { original_text?: string | null; reported_time_text?: string | null },
) => requestJson<SourceEntry>(`${API_BASE}/sources/${id}`, {
  method: 'PATCH',
  body: JSON.stringify(payload),
})
export const getSourceDeletionImpact = (id: string) =>
  requestJson<SourceDeletionImpact>(`${API_BASE}/sources/${id}/deletion-impact`)
export const deleteSource = (id: string) =>
  requestJson<SourceDeletionResult>(`${API_BASE}/sources/${id}`, { method: 'DELETE' })
export function listRecords(sourceId?: string, includeArchived = true, options: {
  q?: string; recordType?: string; offset?: number; ids?: string[]
} = {}) {
  const params = new URLSearchParams({ include_archived: String(includeArchived) })
  if (sourceId) params.set('source_id', sourceId)
  if (options.q) params.set('q', options.q)
  if (options.recordType) params.set('record_type', options.recordType)
  if (options.offset) params.set('offset', String(options.offset))
  for (const id of options.ids ?? []) params.append('ids', id)
  return requestJson<DomainRecord[]>(`${API_BASE}/records?${params}`)
}
export const createRecord = (payload: Record<string, unknown>) =>
  requestJson<DomainRecord>(`${API_BASE}/records`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
export const createDirectRecord = (payload: Record<string, unknown>) =>
  requestJson<DomainRecord>(`${API_BASE}/records/direct`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
export const createExtraction = (
  sourceId: string,
  engine: 'auto' | 'ai' | 'mimo' | 'deepseek' | 'local' = 'auto',
) => requestJson<CandidateBundle>(
  `${API_BASE}/sources/${sourceId}/extractions?engine=${engine}`,
  { method: 'POST' },
)
export const getLatestCandidateBundle = (sourceId: string) =>
  requestJson<CandidateBundle | null>(
    `${API_BASE}/sources/${sourceId}/candidate-bundles/latest`,
  )
export const confirmCandidateBundle = (
  bundleId: string,
  expectedVersion: number,
  selections: Array<{ key: string; payload: Record<string, unknown>; evidence?: string }>,
  ignoredKeys: string[] = [],
  relations?: Array<{ from_key: string; to_key: string }>,
) => requestJson<{
  records: Array<{ key: string; created: boolean; record: DomainRecord }>
  bundle: CandidateBundle
}>(`${API_BASE}/candidate-bundles/${bundleId}/confirm`, {
  method: 'POST',
  body: JSON.stringify({ expected_version: expectedVersion, selections, ignored_keys: ignoredKeys, relations }),
})
export const deferCandidate = (bundleId: string, candidateKey: string, expectedVersion: number) =>
  requestJson<CandidateBundle>(
    `${API_BASE}/candidate-bundles/${bundleId}/suggestions/${encodeURIComponent(candidateKey)}/defer`,
    { method: 'POST', body: JSON.stringify({ expected_version: expectedVersion }) },
  )
export const updateRecord = (id: string, payload: Record<string, unknown>) =>
  requestJson<DomainRecord>(`${API_BASE}/records/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
export interface LedgerRefundList {
  payment: ProjectionRecord
  items: ProjectionRecord[]
  excluded_topic_names: string[]
}
export interface LedgerRefundInput {
  amount_minor: number
  refund_date: string
  description: string | null
  expected_version: number
  request_id: string
  space_ids?: string[]
  stage_id?: string
}
export const listLedgerRefunds = (id: string) => requestJson<LedgerRefundList>(`${API_BASE}/records/${id}/refunds`)
export const registerLedgerRefund = (id: string, payload: LedgerRefundInput) =>
  requestJson<{ payment: ProjectionRecord; refund: ProjectionRecord }>(`${API_BASE}/records/${id}/refunds`, {
    method: 'POST', body: JSON.stringify(payload),
  })
export const deleteRecord = (id: string, expectedVersion?: number) =>
  requestJson<void>(`${API_BASE}/records/${id}?expected_version=${expectedVersion ?? ''}`, { method: 'DELETE' })
export const setRecordArchived = (id: string, archived: boolean, expectedVersion?: number) =>
  requestJson<DomainRecord>(`${API_BASE}/records/${id}/${archived ? 'archive' : 'restore'}?expected_version=${expectedVersion ?? ''}`, {
    method: 'POST',
  })
export const reviewRecordSource = (recordId: string, sourceId: string) =>
  requestJson<DomainRecord>(
    `${API_BASE}/records/${recordId}/source-reviews/${sourceId}`,
    { method: 'POST' },
  )

export const listSpaces = () => requestJson<SpaceEntry[]>(`${API_BASE}/spaces`)
export const createSpace = (payload: Record<string, unknown>) =>
  requestJson<SpaceEntry>(`${API_BASE}/spaces`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
export const deleteSpace = (id: string) =>
  requestJson<void>(`${API_BASE}/spaces/${id}`, { method: 'DELETE' })
export const updateSpace = (id: string, payload: Record<string, unknown>) =>
  requestJson<SpaceEntry>(`${API_BASE}/spaces/${id}`, { method: 'PATCH', body: JSON.stringify(payload) })

export type EntityType = 'materials' | 'vendors' | 'participants' | 'stages'
export const listEntities = (type: EntityType) =>
  requestJson<NamedEntity[]>(`${API_BASE}/${type}`)
export const createEntity = (type: EntityType, payload: Record<string, unknown>) =>
  requestJson<NamedEntity>(`${API_BASE}/${type}`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
export const deleteEntity = (type: EntityType, id: string) =>
  requestJson<void>(`${API_BASE}/${type}/${id}`, { method: 'DELETE' })
export const updateEntity = (type: EntityType, id: string, payload: Record<string, unknown>) =>
  requestJson<NamedEntity>(`${API_BASE}/${type}/${id}`, { method: 'PATCH', body: JSON.stringify(payload) })
export const mergeArchive = (type: EntityType | 'spaces', sourceId: string, targetId: string, allowDistinct = false) =>
  requestJson<{ item: NamedEntity; moved_record_count: number }>(`${API_BASE}/archives/${type}/merge`, {
    method: 'POST',
    body: JSON.stringify({ source_id: sourceId, target_id: targetId, allow_distinct: allowDistinct }),
  })

export interface ArchiveSplitRecord {
  id: string
  title: string
  record_type: string
  occurred_date: string | null
  version: number
  required_record_ids?: string[]
  blocked_reason?: string | null
}

export const listArchiveSplitRecords = (type: EntityType | 'spaces', id: string) =>
  requestJson<ArchiveSplitRecord[]>(`${API_BASE}/archives/${type}/${id}/split-records`)
export const splitArchive = (type: EntityType | 'spaces', id: string, archive: Record<string, unknown>,
  records: Pick<ArchiveSplitRecord, 'id' | 'version'>[]) =>
  requestJson<{ item: NamedEntity; moved_record_count: number }>(`${API_BASE}/archives/${type}/${id}/split`, {
    method: 'POST',
    body: JSON.stringify({ archive, records }),
  })

export const listRelations = (recordId?: string) =>
  requestJson<RecordRelation[]>(
    `${API_BASE}/record-relations${recordId ? `?record_id=${encodeURIComponent(recordId)}` : ''}`,
  )
export const createRelation = (payload: Record<string, unknown>) =>
  requestJson<RecordRelation>(`${API_BASE}/record-relations`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
export const removeRelation = (id: string) =>
  requestJson<void>(`${API_BASE}/record-relations/${id}`, { method: 'DELETE' })

const withQuery = (path: string, params: Record<string, string>) => {
  const query = new URLSearchParams(
    Object.entries(params).filter(([, value]) => value.trim() !== ''),
  )
  return query.size ? `${path}?${query.toString()}` : path
}

export const getRecord = (id: string) =>
  requestJson<ProjectionRecord>(`${API_BASE}/records/${id}`)
export const getSource = (id: string) =>
  requestJson<SourceDetail>(`${API_BASE}/sources/${id}`)
export const listRecordAudit = (id: string) =>
  requestJson<AuditEntry[]>(`${API_BASE}/audit?target_table=records&target_id=${encodeURIComponent(id)}`)
export const getTimeline = (params: Record<string, string> = {}) =>
  requestJson<TimelineResponse>(withQuery(`${API_BASE}/timeline`, params))
export const getLedgerSummary = (params: Record<string, string> = {}) =>
  requestJson<LedgerResponse>(withQuery(`${API_BASE}/ledger/summary`, params))
export const queryLedger = (question: string, signal: AbortSignal) =>
  requestJson<LedgerQueryResponse>(`${API_BASE}/ledger/query`, {
    method: 'POST', body: JSON.stringify({ question }), signal,
  })
export const getIssueBoard = (params: Record<string, string> = {}) =>
  requestJson<IssueBoardResponse>(withQuery(`${API_BASE}/issues/board`, params))
export const getSpaceArchive = (id: string) =>
  requestJson<SpaceArchiveResponse>(`${API_BASE}/spaces/${id}/archive`)
export const searchRecords = (params: Record<string, string>) =>
  requestJson<SearchResponse>(withQuery(`${API_BASE}/search`, params))
export const getOverview = () => requestJson<OverviewResponse>(`${API_BASE}/overview`)
export const getRecordsAnalytics = (params: Record<string, string> = {}) =>
  requestJson<RecordsAnalyticsResponse>(withQuery(`${API_BASE}/records/analytics`, params))
export const getAiAnalyticsOverview = (range = '30d') =>
  requestJson<AiAnalyticsOverview>(`${API_BASE}/ai-analytics/overview?range=${encodeURIComponent(range)}`)
export const getAiAnalyticsRuns = (range = '30d', offset = 0) =>
  requestJson<AiAnalyticsRunsResponse>(
    `${API_BASE}/ai-analytics/runs?range=${encodeURIComponent(range)}&offset=${offset}`,
  )

export const listPitfalls = (state: 'all' | 'unresolved' | 'resolved' = 'all') =>
  requestJson<PitfallListResponse>(`${API_BASE}/pitfalls?state=${state}`)
export const createPitfall = (payload: { occurred_date: string; description: string; topic_ids?: string[] }) =>
  requestJson<PitfallEntry>(`${API_BASE}/pitfalls`, {
    method: 'POST', body: JSON.stringify(payload),
  })
export const updatePitfall = (id: string, payload: { occurred_date: string; description: string; topic_ids?: string[] }) =>
  requestJson<PitfallEntry>(`${API_BASE}/pitfalls/${id}`, {
    method: 'PATCH', body: JSON.stringify(payload),
  })
export const deletePitfall = (id: string) =>
  requestJson<void>(`${API_BASE}/pitfalls/${id}`, { method: 'DELETE' })
export const createPitfallResolution = (
  pitfallId: string,
  payload: { resolved_date: string; content: string },
) => requestJson<PitfallResolution>(`${API_BASE}/pitfalls/${pitfallId}/resolutions`, {
  method: 'POST', body: JSON.stringify(payload),
})
export const updatePitfallResolution = (
  id: string,
  payload: { resolved_date: string; content: string },
) => requestJson<PitfallResolution>(`${API_BASE}/pitfalls/resolutions/${id}`, {
  method: 'PATCH', body: JSON.stringify(payload),
})
export const deletePitfallResolution = (id: string) =>
  requestJson<void>(`${API_BASE}/pitfalls/resolutions/${id}`, { method: 'DELETE' })
export const analyzePitfalls = () =>
  requestJson<PitfallAIAnalysis>(`${API_BASE}/pitfalls/analyze`, { method: 'POST' })

export interface IssueActivity { id: string; record_id: string; kind: 'status' | 'note'; previous_status: string | null; next_status: string | null; content: string | null; created_at: string }
export const listIssueActivities = (id: string) => requestJson<{ items: IssueActivity[] }>(`${API_BASE}/records/${encodeURIComponent(id)}/activities`)
export const appendIssueActivity = (id: string, content: string) => requestJson<{ items: IssueActivity[] }>(`${API_BASE}/records/${encodeURIComponent(id)}/activities`, { method: 'POST', body: JSON.stringify({ content }) })
