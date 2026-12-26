// Central typed API client for AgenticData FastAPI backend

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || '/api'

export interface Source {
  url: string
  tool: string
}

export interface QueryRequest {
  query: string
  chat_id?: string
  mode?: 'data_research' | 'statistical_methodology' | 'external_research'
  dataset_session_id?: string
  allow_external_sharing?: boolean
}

export interface QueryResponse {
  answer: string
  interpretation?: string
  statistical_results?: Record<string, any>
  sources: Source[]
  confidence: number
  tools_used: string[]
  message_id: string
  chat_id: string
  mode?: string
  dataset_session_id?: string | null
}

export interface Message {
  id: string
  chat_id: string
  role: 'user' | 'assistant'
  content: string
  interpretation?: string | null
  statistical_results?: Record<string, any> | null
  sources: Source[]
  confidence: number | null
  tools_used: string[]
  created_at: string
}

export interface PipelineSessionSummary {
  session_id: string
  filename: string
  file_format: string
  file_size_bytes: number
  row_count: number
  column_count: number
  processing_strategy?: string
  size_category?: string
  quality_score_before: number | null
  quality_score_after: number | null
  status: string
  has_cleaned: boolean
  created_at: string | null
  updated_at: string | null
}

export interface WorkspaceSessionsResponse {
  sessions: PipelineSessionSummary[]
  summary: {
    total_datasets: number
    cleaned_datasets: number
    pending_reviews: number
    average_quality_score: number | null
    storage_used_bytes?: number
    storage_quota_bytes?: number
  }
}

export interface UploadClassifyResponse {
  allowed: boolean
  rejection_reason?: string | null
  size_category: string
  strategy: string
  strategy_label: string
  file_format?: string
  file_size_bytes?: number
  estimated_memory_mb?: number
  memory_multiplier?: number
  chunk_size_rows?: number
  use_arrow?: boolean
  exact_metrics_supported?: boolean
  sampling_used?: boolean
  estimated_rows_label?: string
  warnings?: string[]
  rationale?: string
  format_limits_mb?: Record<string, number>
  quota?: { used_mb: number; limit_mb: number }
  hardware?: {
    os: string
    cpu_count: number
    total_ram_mb: number
    available_ram_mb: number
    memory_load_pct: number
    disk_free_gb: number
    safe_memory_budget_mb: number
  } | null
}

export interface JobProgressState {
  status: 'PENDING' | 'RUNNING' | 'SUCCESS' | 'FAILURE' | 'CANCELLED'
  task_id: string
  job_kind?: string
  session_id?: string
  stage?: string
  records_processed?: number
  total_records?: number | null
  progress_pct?: number | null
  message?: string
  started_at?: string
  updated_at?: string
  duration_seconds?: number
  result?: any
  error?: string
}

export interface UploadDatasetResponse {
  session_id: string
  filename: string
  format: string
  size_bytes: number
  row_count: number
  column_count: number
  encoding: string
  delimiter?: string | null
  sheet_names: string[]
  selected_sheet: string | null
  json_structure: string | null
  schema: Array<{
    column: string
    dtype: string
    nullable: boolean
    null_count: number
    unique_count: number
  }>
  preview_rows: Array<Record<string, any>>
  validation_status: string
  sha256?: string
  size_category?: string
  processing_strategy?: string
  strategy_label?: string
  estimated_memory_mb?: number
  exact_metrics_supported?: boolean
  sampling_used?: boolean
  warnings?: string[]
  rationale?: string
}

export interface PreviewRowsResponse {
  source: string
  total_rows: number
  columns: string[]
  rows: Array<Record<string, any>>
}

export function getCsrfToken(): string | null {
  if (typeof document === 'undefined') return null
  const match = document.cookie
    .split('; ')
    .find((row) => row.startsWith('agentic_csrf='))
  return match ? decodeURIComponent(match.split('=').slice(1).join('=')) : null
}

async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const url = `${API_BASE}${path}`
  const method = (options.method || 'GET').toUpperCase()
  const csrf = ['POST', 'PUT', 'PATCH', 'DELETE'].includes(method) ? getCsrfToken() : null

  const res = await fetch(url, {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(csrf ? { 'X-CSRF-Token': csrf } : {}),
      ...options.headers,
    },
    ...options,
  })
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const json = await res.json()
      detail = typeof json.detail === 'string' ? json.detail : JSON.stringify(json.detail || json)
    } catch {
      const txt = await res.text().catch(() => '')
      if (txt) detail = txt
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

// ── Auth API (Cookie Session + CSRF + OAuth + RBAC) ─────────────────────────

export type AuthPortal = 'user' | 'admin'

export interface AuthUser {
  id: string
  email: string
  name: string
  role: 'user' | 'admin'
  organization: string
  email_verified: boolean
  account_status: string
  is_active: boolean
  last_login: string | null
  created_at?: string | null
}

export interface AuthLoginResponse {
  authenticated: boolean
  portal: AuthPortal
  user: AuthUser
}

export interface AuthProvidersResponse {
  google_enabled: boolean
  google_disabled_reason?: string
  smtp_configured: boolean
  password_min_length: number
}

export interface SmtpDeliveryEntry {
  id: string
  recipient_email: string
  email_type: string
  subject: string
  status: string
  attempt_count: number
  error_category?: string | null
  error_message?: string | null
  smtp_response?: string | null
  created_at?: string | null
  sent_at?: string | null
}

export interface SmtpDiagnosticsResponse {
  configured: boolean
  verified: boolean
  config_error?: string | null
  host?: string | null
  port: number
  tls_mode: string
  use_tls: boolean
  from_email: string
  from_name: string
  auth_enabled: boolean
  timeout_seconds: number
  last_success?: SmtpDeliveryEntry | null
  last_failure?: SmtpDeliveryEntry | null
  recent_deliveries: SmtpDeliveryEntry[]
}

export interface SmtpTestResponse {
  accepted: boolean
  verified: boolean
  smtp_host?: string
  smtp_port?: number
  tls_mode?: string
  from_email?: string
  smtp_response?: string | null
  error_category?: string | null
  message: string
  checks: {
    configuration: boolean
    connection: boolean
    tls: boolean
    authentication: boolean
    submission: boolean
  }
}

export async function fetchAuthProviders(): Promise<AuthProvidersResponse> {
  return apiFetch<AuthProvidersResponse>('/auth/providers')
}

export async function loginWithCredentials(
  email: string,
  password: string,
  portal: AuthPortal,
  rememberMe = false
): Promise<AuthLoginResponse> {
  return apiFetch<AuthLoginResponse>('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password, portal, remember_me: rememberMe }),
  })
}

export async function registerUserAccount(payload: {
  name: string
  email: string
  password: string
  confirm_password: string
  organization?: string
  accept_terms: boolean
}): Promise<{ registered: boolean; verification_required: boolean; email_dispatched: boolean; message: string }> {
  return apiFetch('/auth/register', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function verifyEmailToken(token: string): Promise<{ verified: boolean; message: string }> {
  return apiFetch('/auth/verify-email', {
    method: 'POST',
    body: JSON.stringify({ token }),
  })
}

export async function resendVerificationEmail(email: string): Promise<{ sent: boolean; message: string }> {
  return apiFetch('/auth/resend-verification', {
    method: 'POST',
    body: JSON.stringify({ email }),
  })
}

export async function requestPasswordReset(email: string): Promise<{ submitted: boolean; message: string }> {
  return apiFetch('/auth/forgot-password', {
    method: 'POST',
    body: JSON.stringify({ email }),
  })
}

export async function confirmPasswordReset(payload: {
  token: string
  password: string
  confirm_password: string
}): Promise<{ reset: boolean; message: string }> {
  return apiFetch('/auth/reset-password', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function logoutSession(): Promise<void> {
  await apiFetch('/auth/logout', { method: 'POST' })
}

export async function fetchCurrentUser(): Promise<{ user: AuthUser }> {
  return apiFetch<{ user: AuthUser }>('/auth/me')
}

export async function fetchAdminOverview(): Promise<{ metrics: any; recent_security_events: any[] }> {
  return apiFetch('/auth/admin/overview')
}

export async function fetchAdminUsers(q?: string): Promise<{ users: AuthUser[] }> {
  const qs = q ? `?q=${encodeURIComponent(q)}` : ''
  return apiFetch<{ users: AuthUser[] }>(`/auth/admin/users${qs}`)
}

export async function toggleAdminUserActive(userId: string): Promise<{ user: AuthUser }> {
  return apiFetch<{ user: AuthUser }>(`/auth/admin/users/${userId}/toggle-active`, {
    method: 'POST',
  })
}

export async function updateAdminUserRole(
  userId: string,
  role: 'user' | 'admin'
): Promise<{ user: AuthUser }> {
  return apiFetch<{ user: AuthUser }>(`/auth/admin/users/${userId}/role`, {
    method: 'POST',
    body: JSON.stringify({ role }),
  })
}

export async function verifyAdminUserEmail(userId: string): Promise<{ user: AuthUser }> {
  return apiFetch<{ user: AuthUser }>(`/auth/admin/users/${userId}/verify`, {
    method: 'POST',
  })
}

export async function fetchAdminAuditLogs(limit = 100): Promise<{ events: any[] }> {
  return apiFetch<{ events: any[] }>(`/auth/admin/audit-logs?limit=${limit}`)
}

export async function fetchAdminSmtpStatus(): Promise<SmtpDiagnosticsResponse> {
  return apiFetch<SmtpDiagnosticsResponse>('/auth/admin/smtp-status')
}

export async function sendAdminTestEmail(recipientEmail: string): Promise<SmtpTestResponse> {
  return apiFetch<SmtpTestResponse>('/auth/admin/smtp-test', {
    method: 'POST',
    body: JSON.stringify({ recipient_email: recipientEmail }),
  })
}

// ── Health & Pipeline Workspace ─────────────────────────────────────────────

export async function checkBackendHealth(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/health`)
    return res.ok
  } catch {
    return false
  }
}

export async function fetchWorkspaceSessions(limit = 50): Promise<WorkspaceSessionsResponse> {
  return apiFetch<WorkspaceSessionsResponse>(`/pipeline/sessions?limit=${limit}`)
}

export async function classifyDatasetUpload(
  filename: string,
  sizeBytes: number,
  mimeType?: string
): Promise<UploadClassifyResponse> {
  return apiFetch<UploadClassifyResponse>('/pipeline/classify', {
    method: 'POST',
    body: JSON.stringify({ filename, size_bytes: sizeBytes, mime_type: mimeType || null }),
  })
}

export async function cancelPipelineTask(taskId: string): Promise<{ cancelled: boolean; task_id: string }> {
  return apiFetch<{ cancelled: boolean; task_id: string }>(`/pipeline/task/${taskId}/cancel`, {
    method: 'POST',
  })
}

export async function fetchSessionState(sessionId: string): Promise<any> {
  return apiFetch<any>(`/pipeline/${sessionId}`)
}

export async function deletePipelineSession(sessionId: string): Promise<void> {
  await apiFetch(`/pipeline/${sessionId}`, { method: 'DELETE' })
}

export async function selectExcelSheet(sessionId: string, sheetName: string): Promise<any> {
  return apiFetch(`/pipeline/${sessionId}/select-sheet`, {
    method: 'POST',
    body: JSON.stringify({ sheet_name: sheetName }),
  })
}

export async function fetchDatasetPreview(
  sessionId: string,
  params: {
    source?: 'original' | 'cleaned'
    limit?: number
    offset?: number
    column?: string
    filter?: 'missing' | 'outliers'
  } = {}
): Promise<PreviewRowsResponse> {
  const qs = new URLSearchParams()
  if (params.source) qs.set('source', params.source)
  if (params.limit !== undefined) qs.set('limit', String(params.limit))
  if (params.offset !== undefined) qs.set('offset', String(params.offset))
  if (params.column) qs.set('column', params.column)
  if (params.filter) qs.set('filter', params.filter)
  return apiFetch<PreviewRowsResponse>(`/pipeline/${sessionId}/preview?${qs.toString()}`)
}

export async function fetchDeepDiagnostics(sessionId: string): Promise<any> {
  return apiFetch<any>(`/pipeline/${sessionId}/diagnostics`)
}

export async function previewStrategyImpact(sessionId: string, actions: any[]): Promise<any> {
  return apiFetch<any>(`/pipeline/${sessionId}/preview-strategy`, {
    method: 'POST',
    body: JSON.stringify({ actions }),
  })
}

export async function rollbackSessionExecution(sessionId: string): Promise<any> {
  return apiFetch<any>(`/pipeline/${sessionId}/rollback`, { method: 'POST' })
}

// ── Settings API ────────────────────────────────────────────────────────────

export async function fetchSettings(): Promise<{ settings: any; credentials: any }> {
  return apiFetch(`/settings`)
}

export async function updateSettings(payload: Record<string, any>): Promise<{ settings: any; saved: boolean }> {
  return apiFetch(`/settings`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
}

export async function resetSettings(): Promise<{ settings: any; reset: boolean }> {
  return apiFetch(`/settings/reset`, { method: 'POST' })
}

export async function fetchSettingsHistory(): Promise<{ history: any[] }> {
  return apiFetch(`/settings/history`)
}

export async function testLlmConnection(): Promise<{
  connected: boolean
  provider: string
  endpoint: string
  available_models: string[]
  message: string
}> {
  return apiFetch(`/settings/test-connection`, { method: 'POST' })
}

// ── Research API ────────────────────────────────────────────────────────────

export async function runQuery(req: QueryRequest): Promise<QueryResponse> {
  return apiFetch<QueryResponse>('/research/query', {
    method: 'POST',
    body: JSON.stringify(req),
  })
}

export async function fetchResearchSessions(): Promise<{ sessions: any[] }> {
  return apiFetch('/research/sessions')
}

export async function fetchResearchSession(chatId: string): Promise<{ session: any; messages: Message[] }> {
  return apiFetch(`/research/sessions/${chatId}`)
}

export interface Chat {
  id: string
  chat_id: string
  title: string
  created_at: string
  updated_at: string
}

export async function getHistory(): Promise<{ chats: Chat[] }> {
  const res = await fetchResearchSessions()
  return {
    chats: (res.sessions || []).map((s: any) => ({
      id: s.chat_id,
      chat_id: s.chat_id,
      title: s.title || 'Untitled Research',
      created_at: s.created_at || '',
      updated_at: s.updated_at || '',
    })),
  }
}

export async function getChatDetail(chatId: string): Promise<{ chat: any; messages: Message[] }> {
  const res = await fetchResearchSession(chatId)
  return { chat: res.session, messages: res.messages }
}

// ── Admin AI Observability & Evaluation API ─────────────────────────────────

export async function fetchAdminObservabilitySummary(hours: number | null = 24): Promise<any> {
  const qs = hours !== null ? `?hours=${hours}` : ''
  return apiFetch<any>(`/observability/admin/summary${qs}`)
}

export async function fetchAdminTraces(params: {
  limit?: number
  status?: string
  hours?: number | null
} = {}): Promise<{ traces: any[] }> {
  const qs = new URLSearchParams()
  if (params.limit) qs.set('limit', String(params.limit))
  if (params.status) qs.set('status', params.status)
  if (params.hours !== undefined && params.hours !== null) qs.set('hours', String(params.hours))
  return apiFetch<{ traces: any[] }>(`/observability/admin/traces?${qs.toString()}`)
}

export async function fetchAdminTraceDetail(traceId: string): Promise<any> {
  return apiFetch<any>(`/observability/admin/traces/${traceId}`)
}

export async function fetchAdminEvaluations(limit = 25): Promise<{ runs: any[] }> {
  return apiFetch<{ runs: any[] }>(`/observability/admin/evaluations?limit=${limit}`)
}

export async function runAdminEvaluation(
  providerMode: 'deterministic_mock' | 'ollama_live' = 'deterministic_mock',
  modelName?: string
): Promise<any> {
  return apiFetch<any>('/observability/admin/evaluations/run', {
    method: 'POST',
    body: JSON.stringify({ provider_mode: providerMode, model_name: modelName || null }),
  })
}

export async function fetchAdminPipelineAuditTrail(sessionId?: string, limit = 100): Promise<any> {
  const qs = new URLSearchParams({ limit: String(limit) })
  if (sessionId) qs.set('session_id', sessionId)
  return apiFetch<any>(`/observability/admin/audit-trail?${qs.toString()}`)
}

export async function fetchAdminStructuredLogs(limit = 100, severity?: string): Promise<{ logs: any[] }> {
  const qs = new URLSearchParams({ limit: String(limit) })
  if (severity) qs.set('severity', severity)
  return apiFetch<{ logs: any[] }>(`/observability/admin/logs?${qs.toString()}`)
}

export async function acknowledgeAdminAlert(alertId: string): Promise<any> {
  return apiFetch<any>(`/observability/admin/alerts/${alertId}/acknowledge`, { method: 'POST' })
}

export async function updateAdminAlertThresholds(thresholds: Record<string, number>): Promise<any> {
  return apiFetch<any>('/observability/admin/alerts/thresholds', {
    method: 'PUT',
    body: JSON.stringify(thresholds),
  })
}

export async function fetchMyJobAudit(sessionId: string): Promise<any> {
  return apiFetch<any>(`/observability/my-jobs/${sessionId}/audit`)
}

// ── Tool metadata ──────────────────────────────────────────────────────────

export const TOOL_META: Record<string, { label: string; icon: string; color: string }> = {
  web_search: { label: 'Web Search', icon: 'web_search', color: '#0284c7' },
  web_scraper: { label: 'Web Scraper', icon: 'web_scraper', color: '#059669' },
  calculator: { label: 'Calculator', icon: 'calculator', color: '#d97706' },
  database_query: { label: 'Dataset Context', icon: 'database_query', color: '#6d28d9' },
  database_schema: { label: 'Schema Check', icon: 'database_schema', color: '#7c3aed' },
  code_executor: { label: 'Deterministic Stats', icon: 'code_executor', color: '#5b21b6' },
  statistical_profiler: { label: 'Statistical Profiler', icon: 'statistical_profiler', color: '#6d28d9' },
  missingness_analyzer: { label: 'Missingness Analysis', icon: 'missingness_analyzer', color: '#7c3aed' },
  anomaly_detector: { label: 'Anomaly Detector', icon: 'anomaly_detector', color: '#dc2626' },
  local_llm: { label: 'Local LLM', icon: 'local_llm', color: '#6d28d9' },
  info: { label: 'Info', icon: 'info', color: '#64748b' },
}

export function getToolMeta(name: string) {
  return TOOL_META[name] ?? { label: name.replace(/_/g, ' '), icon: 'settings', color: '#6d28d9' }
}

export function formatConfidence(score: number): string {
  return `${Math.round(score * 100)}%`
}

export function confidenceLabel(score: number): string {
  if (score >= 0.85) return 'High'
  if (score >= 0.6) return 'Medium'
  return 'Low'
}

export function confidenceColor(score: number): string {
  if (score >= 0.85) return '#059669'
  if (score >= 0.6) return '#d97706'
  return '#dc2626'
}
