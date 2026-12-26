'use client'

import React, { useEffect, useState } from 'react'
import Link from 'next/link'
import {
  Plug,
  UserCheck,
  Save,
  RotateCcw,
  Wifi,
  CheckCircle2,
  XCircle,
} from 'lucide-react'
import { AppIcon } from '@/components/branding'
import {
  AuthUser,
  fetchAdminUsers,
  fetchSettings,
  updateSettings,
  resetSettings,
  fetchSettingsHistory,
  testLlmConnection,
  toggleAdminUserActive,
} from '@/lib/api'
import { useAuth } from '@/lib/auth-context'
import {
  PageContainer,
  PageHeader,
  SectionCard,
  StatusBadge,
  NoticeBanner,
  SkeletonBlock,
} from '@/components/ui/Primitives'
import { AuthGuard } from '@/components/auth/AuthGuard'

type SettingsSectionKey =
  | 'general'
  | 'ai_models'
  | 'data_privacy'
  | 'execution_safety'
  | 'quality_rules'
  | 'integrations'
  | 'audit_logs'
  | 'account'

const NAV_ITEMS: Array<{ key: SettingsSectionKey; label: string; icon: React.ReactNode }> = [
  { key: 'general', label: 'General', icon: <AppIcon name="settings" size="sm" /> },
  { key: 'ai_models', label: 'AI Models', icon: <AppIcon name="model_config" size="sm" /> },
  { key: 'data_privacy', label: 'Data Privacy', icon: <AppIcon name="security" size="sm" /> },
  { key: 'execution_safety', label: 'Execution Safety', icon: <AppIcon name="validation" size="sm" /> },
  { key: 'quality_rules', label: 'Quality Rules', icon: <AppIcon name="quality_rules" size="sm" /> },
  { key: 'integrations', label: 'Integrations', icon: <Plug className="w-4 h-4" /> },
  { key: 'audit_logs', label: 'Audit Logs', icon: <AppIcon name="audit_trail" size="sm" /> },
  { key: 'account', label: 'Account', icon: <UserCheck className="w-4 h-4" /> },
]

function SettingsWorkspaceContent() {
  const [activeSection, setActiveSection] = useState<SettingsSectionKey>('general')
  const [loading, setLoading] = useState(true)
  const { user, isAuthenticated, isAdmin } = useAuth()
  const [adminUsers, setAdminUsers] = useState<AuthUser[]>([])
  const [usersLoading, setUsersLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [dirty, setDirty] = useState(false)

  const [settings, setSettings] = useState<any>(null)
  const [credentials, setCredentials] = useState<any>({})
  const [history, setHistory] = useState<any[]>([])
  const [statusMessage, setStatusMessage] = useState<{ variant: 'success' | 'danger' | 'info'; text: string } | null>(null)
  const [connResult, setConnResult] = useState<any>(null)
  const [testingConn, setTestingConn] = useState(false)

  const loadAll = async () => {
    setLoading(true)
    try {
      const [cfgRes, histRes] = await Promise.all([
        fetchSettings(),
        fetchSettingsHistory().catch(() => ({ history: [] })),
      ])
      setSettings(cfgRes.settings)
      setCredentials(cfgRes.credentials || {})
      setHistory(histRes.history || [])
      setDirty(false)
    } catch (err: any) {
      setStatusMessage({ variant: 'danger', text: err?.message || 'Failed to load platform settings.' })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadAll()
  }, [])

  useEffect(() => {
    if (isAdmin && activeSection === 'account') {
      setUsersLoading(true)
      fetchAdminUsers()
        .then((res) => setAdminUsers(res.users || []))
        .catch(() => {})
        .finally(() => setUsersLoading(false))
    }
  }, [isAdmin, activeSection])

  const handleToggleUserStatus = async (userId: string) => {
    if (!isAdmin) return
    try {
      const res = await toggleAdminUserActive(userId)
      setAdminUsers((prev) => prev.map((u) => (u.id === userId ? res.user : u)))
    } catch (err: any) {
      setStatusMessage({ variant: 'danger', text: err?.message || 'Unable to update user status.' })
    }
  }

  const updateField = (section: string, field: string, value: any) => {
    setSettings((prev: any) => ({
      ...prev,
      [section]: {
        ...(prev?.[section] || {}),
        [field]: value,
      },
    }))
    setDirty(true)
    setStatusMessage(null)
  }

  const handleSave = async () => {
    if (!settings) return
    const maxDrop = Number(settings.execution_safety?.max_row_drop_percentage ?? 20)
    const zscore = Number(settings.execution_safety?.zscore_threshold ?? 3)
    const iqrMult = Number(settings.execution_safety?.iqr_multiplier ?? 1.5)
    const minScore = Number(settings.quality_rules?.min_acceptable_score ?? 60)

    if (Number.isNaN(maxDrop) || maxDrop < 0 || maxDrop > 100) {
      setStatusMessage({ variant: 'danger', text: 'Max row drop percentage must be between 0 and 100.' })
      return
    }
    if (Number.isNaN(zscore) || zscore < 1.5 || zscore > 6.0) {
      setStatusMessage({ variant: 'danger', text: 'Z-score threshold must be between 1.5 and 6.0.' })
      return
    }
    if (Number.isNaN(iqrMult) || iqrMult < 0.5 || iqrMult > 5.0) {
      setStatusMessage({ variant: 'danger', text: 'IQR multiplier must be between 0.5 and 5.0.' })
      return
    }
    if (Number.isNaN(minScore) || minScore < 0 || minScore > 100) {
      setStatusMessage({ variant: 'danger', text: 'Minimum acceptable quality score must be between 0 and 100.' })
      return
    }

    setSaving(true)
    try {
      const res = await updateSettings({ ...settings, section: activeSection })
      setSettings(res.settings)
      setDirty(false)
      const histRes = await fetchSettingsHistory().catch(() => ({ history: [] }))
      setHistory(histRes.history || [])
      setStatusMessage({ variant: 'success', text: 'Settings persisted to workspace database.' })
    } catch (err: any) {
      setStatusMessage({ variant: 'danger', text: err?.message || 'Failed to save settings.' })
    } finally {
      setSaving(false)
    }
  }

  const handleReset = async () => {
    setSaving(true)
    try {
      const res = await resetSettings()
      setSettings(res.settings)
      setDirty(false)
      const histRes = await fetchSettingsHistory().catch(() => ({ history: [] }))
      setHistory(histRes.history || [])
      setStatusMessage({ variant: 'info', text: 'Settings restored to safe platform defaults.' })
    } catch (err: any) {
      setStatusMessage({ variant: 'danger', text: err?.message || 'Reset failed.' })
    } finally {
      setSaving(false)
    }
  }

  const handleTestConnection = async () => {
    setTestingConn(true)
    try {
      const res = await testLlmConnection()
      setConnResult(res)
    } catch (err: any) {
      setConnResult({
        connected: false,
        provider: settings?.ai_models?.provider || 'ollama',
        message: err?.message || 'Connection check failed.',
        available_models: [],
      })
    } finally {
      setTestingConn(false)
    }
  }

  return (
    <PageContainer className="py-8 space-y-6">
      <PageHeader
        title="Platform Settings & Safety Policies"
        subtitle="Configure execution thresholds, quality rules, privacy guardrails, and LLM inference connectivity."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {dirty && <StatusBadge variant="warning">Unsaved Changes</StatusBadge>}
            <button
              type="button"
              onClick={handleReset}
              disabled={saving || loading || !isAdmin}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 disabled:opacity-50"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset Defaults</span>
            </button>
            <button
              type="button"
              onClick={handleSave}
              disabled={saving || loading || !settings || !isAdmin}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              <span>{saving ? 'Saving...' : 'Save Configuration'}</span>
            </button>
          </div>
        }
      />

      {!isAdmin && (
        <NoticeBanner
          variant="warning"
          title="Read-Only Settings View"
          message="Administrator privileges are required to modify platform safety policies, thresholds, or test server LLM connections."
        />
      )}

      {statusMessage && (
        <NoticeBanner
          variant={statusMessage.variant}
          title={statusMessage.variant === 'danger' ? 'Validation Error' : 'Configuration Status'}
          message={statusMessage.text}
        />
      )}

      {loading ? (
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
          <SkeletonBlock className="h-64" />
          <div className="lg:col-span-3">
            <SkeletonBlock className="h-80" />
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
          {/* Left Section Nav */}
          <aside className="rounded-xl border border-slate-200 bg-white p-2 h-fit space-y-1 shadow-2xs">
            {NAV_ITEMS.map((item) => {
              const active = activeSection === item.key
              return (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => setActiveSection(item.key)}
                  className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-xs font-semibold transition-colors ${
                    active
                      ? 'bg-violet-50 text-violet-800 border border-violet-200'
                      : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900 border border-transparent'
                  }`}
                >
                  {item.icon}
                  <span>{item.label}</span>
                </button>
              )
            })}
          </aside>

          {/* Main Section Panel */}
          <div className="lg:col-span-3 space-y-6">
            {activeSection === 'general' && (
              <SectionCard title="General Workspace Configuration" subtitle="Core workspace identity and default export format">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">Workspace Name</label>
                    <input
                      type="text"
                      value={settings?.general?.workspace_name || ''}
                      onChange={(e) => updateField('general', 'workspace_name', e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">Default Export Format</label>
                    <select
                      value={settings?.general?.default_export_format || 'csv'}
                      onChange={(e) => updateField('general', 'default_export_format', e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white"
                    >
                      <option value="csv">CSV (.csv)</option>
                      <option value="xlsx">Excel (.xlsx)</option>
                      <option value="json">JSON (.json)</option>
                      <option value="parquet">Parquet (.parquet)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">Runtime Environment</label>
                    <input
                      type="text"
                      readOnly
                      value={settings?.general?.environment || 'development'}
                      className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs text-slate-500 bg-slate-50"
                    />
                  </div>
                </div>
              </SectionCard>
            )}

            {activeSection === 'ai_models' && (
              <SectionCard
                title="AI Reasoning Engine"
                subtitle="Configure the LLM provider used strictly for explainable strategy formulation (never execution)"
                actions={
                  <button
                    type="button"
                    onClick={handleTestConnection}
                    disabled={testingConn}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-violet-200 bg-violet-50 text-violet-800 hover:bg-violet-100 text-xs font-semibold"
                  >
                    <Wifi className="w-3.5 h-3.5" />
                    <span>{testingConn ? 'Testing...' : 'Test Connection'}</span>
                  </button>
                }
              >
                <div className="space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1.5">Inference Provider</label>
                      <select
                        value={settings?.ai_models?.provider || 'ollama'}
                        onChange={(e) => updateField('ai_models', 'provider', e.target.value)}
                        className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white"
                      >
                        <option value="ollama">Local Ollama (Recommended Privacy)</option>
                        <option value="openai">OpenAI Compatible Endpoint</option>
                        <option value="anthropic">Anthropic Claude</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1.5">Model Identifier</label>
                      <input
                        type="text"
                        value={settings?.ai_models?.model_name || ''}
                        onChange={(e) => updateField('ai_models', 'model_name', e.target.value)}
                        className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs font-mono text-slate-900 bg-white"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1.5">Sampling Temperature</label>
                      <input
                        type="number"
                        step="0.1"
                        min="0"
                        max="1"
                        value={settings?.ai_models?.temperature ?? 0.0}
                        onChange={(e) => updateField('ai_models', 'temperature', Number(e.target.value))}
                        className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white"
                      />
                    </div>
                  </div>

                  {connResult && (
                    <div
                      className={`rounded-xl border p-3.5 text-xs ${
                        connResult.connected
                          ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                          : 'bg-amber-50 border-amber-200 text-amber-900'
                      }`}
                    >
                      <div className="flex items-center gap-2 font-semibold">
                        {connResult.connected ? (
                          <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                        ) : (
                          <XCircle className="w-4 h-4 text-amber-600" />
                        )}
                        <span>{connResult.message}</span>
                      </div>
                      {connResult.available_models?.length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {connResult.available_models.map((m: string) => (
                            <span
                              key={m}
                              className="font-mono text-[11px] px-2 py-0.5 rounded bg-white border border-emerald-200 text-emerald-800"
                            >
                              {m}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </SectionCard>
            )}

            {activeSection === 'data_privacy' && (
              <SectionCard title="Data Privacy & Isolation Guardrails" subtitle="Enforce zero-raw-row leakage into LLM prompts">
                <div className="space-y-4">
                  <NoticeBanner
                    variant="info"
                    title="Mandatory Privacy Enforcement"
                    message="Send Raw Rows to LLM is permanently locked OFF server-side. Only statistical summaries and column schemas are ever passed to inference models."
                  />

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <label className="flex items-start gap-2.5 p-3.5 rounded-xl border border-slate-200 bg-slate-50 cursor-not-allowed">
                      <input
                        type="checkbox"
                        checked={false}
                        disabled
                        className="mt-0.5 h-4 w-4 rounded border-slate-300"
                      />
                      <div className="text-xs">
                        <div className="font-semibold text-slate-900">Send Raw Dataset Rows to LLM (Locked Off)</div>
                        <div className="text-slate-500">Server-side policy prevents enabling raw record transmission.</div>
                      </div>
                    </label>

                    <label className="flex items-start gap-2.5 p-3.5 rounded-xl border border-slate-200 bg-white cursor-pointer">
                      <input
                        type="checkbox"
                        checked={Boolean(settings?.data_privacy?.pii_auto_mask_recommended)}
                        onChange={(e) => updateField('data_privacy', 'pii_auto_mask_recommended', e.target.checked)}
                        className="mt-0.5 h-4 w-4 rounded border-slate-300 text-violet-700"
                      />
                      <div className="text-xs">
                        <div className="font-semibold text-slate-900">Recommend PII Masking</div>
                        <div className="text-slate-500">Flag email, phone, and SSN-like fields for deterministic redaction.</div>
                      </div>
                    </label>

                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1.5">Artifact Retention (Days)</label>
                      <input
                        type="number"
                        min={1}
                        max={365}
                        value={settings?.data_privacy?.retention_days ?? 30}
                        onChange={(e) => updateField('data_privacy', 'retention_days', Number(e.target.value))}
                        className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white"
                      />
                    </div>
                  </div>
                </div>
              </SectionCard>
            )}

            {activeSection === 'execution_safety' && (
              <SectionCard
                title="Policy & Execution Safety Thresholds"
                subtitle="Live backend thresholds evaluated by the Strategy Safety Validator before any execution runs"
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                      Max Allowed Row Loss (%)
                    </label>
                    <input
                      type="number"
                      step="1"
                      min="0"
                      max="100"
                      value={settings?.execution_safety?.max_row_drop_percentage ?? 20}
                      onChange={(e) => updateField('execution_safety', 'max_row_drop_percentage', Number(e.target.value))}
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                      Max Dropped Columns per Run
                    </label>
                    <input
                      type="number"
                      min="0"
                      max="50"
                      value={settings?.execution_safety?.max_column_drop_count ?? 3}
                      onChange={(e) => updateField('execution_safety', 'max_column_drop_count', Number(e.target.value))}
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">Z-Score Anomaly Threshold</label>
                    <input
                      type="number"
                      step="0.1"
                      min="1.5"
                      max="6.0"
                      value={settings?.execution_safety?.zscore_threshold ?? 3.0}
                      onChange={(e) => updateField('execution_safety', 'zscore_threshold', Number(e.target.value))}
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">IQR Fence Multiplier</label>
                    <input
                      type="number"
                      step="0.1"
                      min="0.5"
                      max="5.0"
                      value={settings?.execution_safety?.iqr_multiplier ?? 1.5}
                      onChange={(e) => updateField('execution_safety', 'iqr_multiplier', Number(e.target.value))}
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white"
                    />
                  </div>
                </div>
              </SectionCard>
            )}

            {activeSection === 'quality_rules' && (
              <SectionCard title="Quality Acceptance Rules" subtitle="Baseline thresholds used for post-cleaning review">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                      Minimum Acceptable Quality Score (0–100)
                    </label>
                    <input
                      type="number"
                      min="0"
                      max="100"
                      value={settings?.quality_rules?.min_acceptable_score ?? 60}
                      onChange={(e) => updateField('quality_rules', 'min_acceptable_score', Number(e.target.value))}
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">Max Tolerable Missingness (%)</label>
                    <input
                      type="number"
                      min="0"
                      max="100"
                      value={settings?.quality_rules?.max_allowed_missing_pct ?? 5}
                      onChange={(e) => updateField('quality_rules', 'max_allowed_missing_pct', Number(e.target.value))}
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white"
                    />
                  </div>
                  <label className="sm:col-span-2 flex items-start gap-2.5 p-3.5 rounded-xl border border-slate-200 bg-white cursor-pointer">
                    <input
                      type="checkbox"
                      checked={Boolean(settings?.quality_rules?.conservative_clinical_financial_mode)}
                      onChange={(e) =>
                        updateField('quality_rules', 'conservative_clinical_financial_mode', e.target.checked)
                      }
                      className="mt-0.5 h-4 w-4 rounded border-slate-300 text-violet-700"
                    />
                    <div className="text-xs">
                      <div className="font-semibold text-slate-900">Conservative Clinical & Financial Mode</div>
                      <div className="text-slate-500">
                        Prefer flagging or preserving sensitive missing measurements and outliers instead of automatic mutation.
                      </div>
                    </div>
                  </label>
                </div>
              </SectionCard>
            )}

            {activeSection === 'integrations' && (
              <SectionCard
                title="Backend Services & Credential Status"
                subtitle="Read-only environment status reported by FastAPI (secret keys are never transmitted to browsers)"
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                  {[
                    { label: 'Ollama Endpoint Configured', ok: Boolean(credentials?.ollama_endpoint_configured) },
                    { label: 'OpenAI Server Key Present', ok: Boolean(credentials?.openai_api_key_configured) },
                    { label: 'Anthropic Server Key Present', ok: Boolean(credentials?.anthropic_api_key_configured) },
                    { label: 'Persistence Database Connected', ok: Boolean(settings?.integrations?.database_connected) },
                  ].map((item) => (
                    <div
                      key={item.label}
                      className="flex items-center justify-between p-3.5 rounded-xl border border-slate-200 bg-slate-50/70"
                    >
                      <span className="font-semibold text-slate-800">{item.label}</span>
                      <StatusBadge variant={item.ok ? 'success' : 'neutral'}>
                        {item.ok ? 'Configured' : 'Not Set'}
                      </StatusBadge>
                    </div>
                  ))}
                  <div className="sm:col-span-2 flex items-center justify-between p-3.5 rounded-xl border border-slate-200 bg-white">
                    <span className="font-semibold text-slate-800">Task Worker Execution Mode</span>
                    <StatusBadge variant="purple">{settings?.integrations?.celery_mode || 'unknown'}</StatusBadge>
                  </div>
                </div>
              </SectionCard>
            )}

            {activeSection === 'audit_logs' && (
              <SectionCard title="Configuration Change Audit History" subtitle="Persisted settings mutations recorded in SQLite">
                {history.length === 0 ? (
                  <p className="text-xs text-slate-500 py-4">No settings changes recorded yet.</p>
                ) : (
                  <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden">
                    {history.map((h) => (
                      <div key={h.id} className="px-4 py-3 bg-white flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
                        <div>
                          <span className="font-semibold text-slate-900">{h.summary}</span>
                          <span className="ml-2 font-mono text-[11px] text-violet-700">[{h.section}]</span>
                        </div>
                        <span className="text-slate-400 text-[11px]">{h.changed_at}</span>
                      </div>
                    ))}
                  </div>
                )}
              </SectionCard>
            )}

            {activeSection === 'account' && (
              <div className="space-y-6">
                <SectionCard title="Workspace Session & Access Control" subtitle="Role-based User and Administrator authentication status">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-xl border border-slate-200 bg-slate-50">
                    <div>
                      {isAuthenticated && user ? (
                        <div className="space-y-1">
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-bold text-slate-900">{user.name}</span>
                            <StatusBadge variant={isAdmin ? 'warning' : 'purple'}>
                              {isAdmin ? 'Admin' : 'User'}
                            </StatusBadge>
                          </div>
                          <div className="text-xs text-slate-500">
                            {user.email} · {user.organization}
                          </div>
                        </div>
                      ) : (
                        <>
                          <div className="text-xs font-bold text-slate-900">Guest Workspace Session</div>
                          <div className="text-xs text-slate-500 mt-0.5">
                            Sign in through the User or Admin portal for role-scoped governance and account auditing.
                          </div>
                        </>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        href="/login"
                        className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-800"
                      >
                        User Sign In
                      </Link>
                      <Link
                        href="/admin/login"
                        className="px-3.5 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold"
                      >
                        Admin Portal
                      </Link>
                    </div>
                  </div>
                </SectionCard>

                {isAdmin && (
                  <SectionCard
                    title="Admin User Directory"
                    subtitle="Manage registered workspace User and Administrator accounts"
                  >
                    {usersLoading ? (
                      <p className="text-xs text-slate-500 py-4">Loading workspace accounts...</p>
                    ) : (
                      <div className="overflow-x-auto border border-slate-200 rounded-xl">
                        <table className="w-full text-left text-xs">
                          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                            <tr>
                              <th className="py-2.5 px-3 font-semibold">Name</th>
                              <th className="py-2.5 px-3 font-semibold">Email</th>
                              <th className="py-2.5 px-3 font-semibold">Role</th>
                              <th className="py-2.5 px-3 font-semibold">Status</th>
                              <th className="py-2.5 px-3 font-semibold text-right">Action</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100 bg-white">
                            {adminUsers.map((u) => (
                              <tr key={u.id}>
                                <td className="py-2.5 px-3 font-semibold text-slate-900">{u.name}</td>
                                <td className="py-2.5 px-3 font-mono text-slate-600">{u.email}</td>
                                <td className="py-2.5 px-3">
                                  <StatusBadge variant={u.role === 'admin' ? 'warning' : 'purple'}>
                                    {u.role}
                                  </StatusBadge>
                                </td>
                                <td className="py-2.5 px-3">
                                  <StatusBadge variant={u.is_active ? 'success' : 'danger'}>
                                    {u.is_active ? 'Active' : 'Disabled'}
                                  </StatusBadge>
                                </td>
                                <td className="py-2.5 px-3 text-right">
                                  <button
                                    type="button"
                                    disabled={u.id === user?.id}
                                    onClick={() => handleToggleUserStatus(u.id)}
                                    className="px-2.5 py-1 rounded border border-slate-200 bg-white hover:bg-slate-50 text-[11px] font-semibold text-slate-700 disabled:opacity-40"
                                  >
                                    {u.is_active ? 'Disable' : 'Enable'}
                                  </button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </SectionCard>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </PageContainer>
  )
}

export default function SettingsPage() {
  return (
    <AuthGuard>
      <SettingsWorkspaceContent />
    </AuthGuard>
  )
}
