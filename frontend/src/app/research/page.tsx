'use client'

import React, { useEffect, useState } from 'react'
import {
  Plus,
  Download,
  ShieldCheck,
  MessageSquare,
  Menu,
  X,
  ChevronDown,
  ChevronRight,
} from 'lucide-react'
import { AppIcon, BrandIllustration } from '@/components/branding'
import {
  API_BASE,
  Message,
  PipelineSessionSummary,
  fetchResearchSession,
  fetchResearchSessions,
  fetchWorkspaceSessions,
  runQuery,
} from '@/lib/api'
import { ChatInput } from '@/components/ChatInput'
import { ConfidenceBar } from '@/components/ConfidenceBar'
import { SourcesList } from '@/components/SourcesList'
import { ToolBadge } from '@/components/ToolBadge'
import { PageContainer, PageHeader, StatusBadge, NoticeBanner } from '@/components/ui/Primitives'
import { AuthGuard } from '@/components/auth/AuthGuard'

type ResearchMode = 'data_research' | 'statistical_methodology' | 'external_research'

const MODE_META: Record<
  ResearchMode,
  { label: string; desc: string; icon: React.ReactNode }
> = {
  data_research: {
    label: 'Dataset Intelligence',
    desc: 'Analyze selected dataset distributions, missingness, and outliers locally',
    icon: <AppIcon name="database_query" size="xs" />,
  },
  statistical_methodology: {
    label: 'Statistical Methodology',
    desc: 'Deterministic bounds, Z-score / IQR formulas, and imputation policy checks',
    icon: <AppIcon name="calculator" size="xs" />,
  },
  external_research: {
    label: 'External Research',
    desc: 'Methodology comparison with explicit opt-in context isolation controls',
    icon: <AppIcon name="web_search" size="xs" />,
  },
}

const STARTER_PROMPTS: Record<ResearchMode, string[]> = {
  data_research: [
    'Summarize missingness patterns and anomaly risks for the selected dataset.',
    'Which columns show strong linear correlation or potential leakage?',
    'Explain why median imputation vs mode imputation applies to this schema.',
  ],
  statistical_methodology: [
    'Calculate 2-sigma and 3-sigma Z-score bounds for mean=120 std=15.',
    'When should IQR capping be preferred over Z-score filtering?',
    'Explain the 5-dimension deterministic quality scoring weights.',
  ],
  external_research: [
    'Compare MCAR vs MAR vs MNAR missingness diagnostics best practices.',
    'What conservative clinical safeguards apply before imputing lab vitals?',
  ],
}

function ResearchWorkspaceContent() {
  const [mode, setMode] = useState<ResearchMode>('data_research')
  const [datasets, setDatasets] = useState<PipelineSessionSummary[]>([])
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>('')
  const [allowExternalSharing, setAllowExternalSharing] = useState(false)

  const [sessions, setSessions] = useState<any[]>([])
  const [activeChatId, setActiveChatId] = useState<string | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [loading, setLoading] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false)
  const [expandedStats, setExpandedStats] = useState<Record<string, boolean>>({})

  const refreshSidebarData = async () => {
    try {
      const [ws, rs] = await Promise.all([
        fetchWorkspaceSessions(50).catch(() => ({ sessions: [] })),
        fetchResearchSessions().catch(() => ({ sessions: [] })),
      ])
      setDatasets(ws.sessions || [])
      setSessions(rs.sessions || [])
    } catch {
      // Non-blocking
    }
  }

  useEffect(() => {
    refreshSidebarData()
  }, [])

  const openChatSession = async (chatId: string) => {
    setErrorMsg(null)
    try {
      const res = await fetchResearchSession(chatId)
      setActiveChatId(chatId)
      setMessages(res.messages || [])
      if (res.session?.mode && MODE_META[res.session.mode as ResearchMode]) {
        setMode(res.session.mode as ResearchMode)
      }
      if (res.session?.dataset_session_id) {
        setSelectedDatasetId(res.session.dataset_session_id)
      }
      setMobileSidebarOpen(false)
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to load conversation history.')
    }
  }

  const startNewChat = () => {
    setActiveChatId(null)
    setMessages([])
    setErrorMsg(null)
    setMobileSidebarOpen(false)
  }

  const handleSend = async (query: string) => {
    setErrorMsg(null)
    const tempUserMsg: Message = {
      id: `local-${Date.now()}`,
      chat_id: activeChatId || 'pending',
      role: 'user',
      content: query,
      sources: [],
      confidence: null,
      tools_used: [],
      created_at: new Date().toISOString(),
    }
    setMessages((prev) => [...prev, tempUserMsg])
    setLoading(true)

    try {
      const res = await runQuery({
        query,
        chat_id: activeChatId || undefined,
        mode,
        dataset_session_id: selectedDatasetId || undefined,
        allow_external_sharing: allowExternalSharing,
      })

      setActiveChatId(res.chat_id)
      const assistantMsg: Message = {
        id: res.message_id,
        chat_id: res.chat_id,
        role: 'assistant',
        content: res.answer,
        interpretation: res.interpretation || null,
        statistical_results: res.statistical_results || null,
        sources: res.sources || [],
        confidence: res.confidence,
        tools_used: res.tools_used || [],
        created_at: new Date().toISOString(),
      }
      setMessages((prev) => [...prev, assistantMsg])
      refreshSidebarData()
    } catch (err: any) {
      setErrorMsg(err?.message || 'Research query failed.')
    } finally {
      setLoading(false)
    }
  }

  const selectedDataset = datasets.find((d) => d.session_id === selectedDatasetId)

  const sidebarContent = (
    <div className="flex flex-col h-full space-y-5">
      <button
        type="button"
        onClick={startNewChat}
        className="w-full inline-flex items-center justify-center gap-2 px-3.5 py-2.5 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold transition-colors shadow-2xs"
      >
        <Plus className="w-4 h-4" />
        <span>New Research Session</span>
      </button>

      {/* Research Mode */}
      <div className="space-y-2">
        <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Research Mode</div>
        <div className="space-y-1.5">
          {(Object.keys(MODE_META) as ResearchMode[]).map((k) => {
            const m = MODE_META[k]
            const active = mode === k
            return (
              <button
                key={k}
                type="button"
                onClick={() => setMode(k)}
                className={`w-full text-left p-2.5 rounded-xl border transition-colors ${
                  active
                    ? 'border-violet-300 bg-violet-50 text-violet-900'
                    : 'border-slate-200 bg-white hover:bg-slate-50 text-slate-700'
                }`}
              >
                <div className="flex items-center gap-2 text-xs font-semibold">
                  <span className={active ? 'text-violet-700' : 'text-slate-500'}>{m.icon}</span>
                  <span>{m.label}</span>
                </div>
                <div className="text-[11px] text-slate-500 mt-1 leading-snug">{m.desc}</div>
              </button>
            )
          })}
        </div>
      </div>

      {/* Dataset Context Picker */}
      <div className="space-y-2">
        <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-500">
          Dataset Grounding Context
        </label>
        <select
          value={selectedDatasetId}
          onChange={(e) => setSelectedDatasetId(e.target.value)}
          className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white text-xs text-slate-800"
        >
          <option value="">No specific dataset (General)</option>
          {datasets.map((d) => (
            <option key={d.session_id} value={d.session_id}>
              {d.filename} ({d.row_count.toLocaleString()} rows)
            </option>
          ))}
        </select>

        {mode === 'external_research' && (
          <label className="flex items-start gap-2 text-[11px] text-slate-600 p-2 rounded-lg border border-slate-200 bg-slate-50 cursor-pointer">
            <input
              type="checkbox"
              checked={allowExternalSharing}
              onChange={(e) => setAllowExternalSharing(e.target.checked)}
              className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300 text-violet-700"
            />
            <span>Permit sanitized schema summary in external lookup (raw rows always blocked)</span>
          </label>
        )}
      </div>

      {/* Saved Sessions */}
      <div className="flex-1 min-h-0 flex flex-col space-y-2">
        <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Saved Conversations</div>
        <div className="flex-1 overflow-y-auto space-y-1 pr-1">
          {sessions.length === 0 ? (
            <p className="text-xs text-slate-400 py-2">No persisted sessions yet.</p>
          ) : (
            sessions.map((s) => (
              <button
                key={s.chat_id}
                type="button"
                onClick={() => openChatSession(s.chat_id)}
                className={`w-full text-left px-3 py-2 rounded-lg text-xs transition-colors flex items-start gap-2 ${
                  activeChatId === s.chat_id
                    ? 'bg-violet-50 text-violet-900 border border-violet-200 font-semibold'
                    : 'text-slate-700 hover:bg-slate-100 border border-transparent'
                }`}
              >
                <MessageSquare className="w-3.5 h-3.5 shrink-0 mt-0.5 text-slate-400" />
                <span className="truncate">{s.title || 'Untitled Research'}</span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  )

  return (
    <PageContainer className="py-6 space-y-4">
      <PageHeader
        title="AI Data & Methodology Research"
        subtitle="Combine deterministic Pandas statistics, dataset profiling signals, and explainable synthesis without leaking raw records."
        badge={<StatusBadge variant="success">Privacy Guarded · Local Stats</StatusBadge>}
        actions={
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileSidebarOpen(true)}
              className="lg:hidden inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700"
            >
              <Menu className="w-4 h-4" />
              <span>Sessions & Mode</span>
            </button>
            {activeChatId && (
              <a
                href={`${API_BASE}/research/sessions/${activeChatId}/export`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
              >
                <Download className="w-3.5 h-3.5 text-violet-700" />
                <span>Export Markdown</span>
              </a>
            )}
          </div>
        }
      />

      {errorMsg && <NoticeBanner variant="danger" title="Research Error" message={errorMsg} />}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Desktop Sidebar */}
        <aside className="hidden lg:block lg:col-span-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs min-h-[600px]">
          {sidebarContent}
        </aside>

        {/* Mobile Drawer */}
        {mobileSidebarOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <div className="fixed inset-0 bg-slate-900/40" onClick={() => setMobileSidebarOpen(false)} />
            <div className="relative w-80 max-w-[85vw] bg-white h-full p-4 overflow-y-auto z-10 shadow-xl">
              <div className="flex justify-end mb-2">
                <button
                  type="button"
                  onClick={() => setMobileSidebarOpen(false)}
                  className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              {sidebarContent}
            </div>
          </div>
        )}

        {/* Chat Workspace */}
        <div className="lg:col-span-9 rounded-2xl border border-slate-200 bg-white shadow-2xs flex flex-col min-h-[600px] overflow-hidden">
          {/* Privacy Context Strip */}
          <div className="px-5 py-3 border-b border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2 text-slate-700">
              <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
              <span>
                Mode: <strong className="text-slate-900">{MODE_META[mode].label}</strong>
                {selectedDataset ? (
                  <>
                    {' '}
                    · Grounded on{' '}
                    <span className="font-mono font-semibold text-violet-700">{selectedDataset.filename}</span>
                  </>
                ) : (
                  ' · General Workspace Mode'
                )}
              </span>
            </div>
            <span className="text-[11px] text-slate-500">
              Raw dataset rows never sent to external LLMs
            </span>
          </div>

          {/* Messages Stream */}
          <div className="flex-1 p-5 space-y-5 overflow-y-auto max-h-[520px]">
            {messages.length === 0 ? (
              <div className="py-10 text-center max-w-xl mx-auto space-y-4">
                <BrandIllustration kind="ai_analysis" size="md" />
                <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-violet-50 text-violet-800 border border-violet-200 text-xs font-semibold">
                  {MODE_META[mode].icon}
                  <span>{MODE_META[mode].label}</span>
                </div>
                <h2 className="text-lg font-bold text-slate-900">
                  Ask grounded questions about your datasets or cleaning methodology
                </h2>
                <p className="text-xs text-slate-500 leading-relaxed">
                  Responses explicitly separate deterministic Pandas statistics from language-model interpretation and record provenance.
                </p>
                <div className="flex flex-wrap justify-center gap-2 pt-2">
                  {STARTER_PROMPTS[mode].map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleSend(prompt)}
                      className="text-left px-3 py-2 rounded-xl border border-slate-200 bg-slate-50 hover:bg-violet-50 hover:border-violet-200 text-xs text-slate-700 transition-colors"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => {
                const isUser = msg.role === 'user'
                const statsExpanded = !!expandedStats[msg.id]
                return (
                  <div
                    key={msg.id}
                    className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
                  >
                    {isUser ? (
                      <div className="max-w-2xl rounded-2xl bg-violet-700 text-white px-4 py-3 text-xs leading-relaxed shadow-2xs">
                        {msg.content}
                      </div>
                    ) : (
                      <div className="w-full max-w-3xl rounded-2xl border border-slate-200 bg-slate-50/70 p-4 space-y-3">
                        {/* Primary Answer */}
                        <div className="text-xs text-slate-800 whitespace-pre-wrap leading-relaxed">
                          {msg.content}
                        </div>

                        {/* Model Interpretation */}
                        {msg.interpretation && (
                          <div className="rounded-xl border border-violet-200 bg-violet-50/50 p-3 text-xs text-slate-700">
                            <div className="text-[11px] font-bold uppercase tracking-wider text-violet-800 mb-1">
                              Model Interpretation
                            </div>
                            <p className="whitespace-pre-wrap leading-relaxed">{msg.interpretation}</p>
                          </div>
                        )}

                        {/* Deterministic Statistical Results */}
                        {msg.statistical_results && Object.keys(msg.statistical_results).length > 0 && (
                          <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
                            <button
                              type="button"
                              onClick={() =>
                                setExpandedStats((prev) => ({ ...prev, [msg.id]: !prev[msg.id] }))
                              }
                              className="w-full flex items-center justify-between px-3.5 py-2.5 bg-slate-50 hover:bg-slate-100 text-xs font-semibold text-slate-800"
                            >
                              <span>Deterministic Statistical Results (Verified Locally)</span>
                              {statsExpanded ? (
                                <ChevronDown className="w-4 h-4 text-slate-500" />
                              ) : (
                                <ChevronRight className="w-4 h-4 text-slate-500" />
                              )}
                            </button>
                            {statsExpanded && (
                              <pre className="p-3.5 text-[11px] font-mono text-slate-700 overflow-x-auto bg-white max-h-64">
                                {JSON.stringify(msg.statistical_results, null, 2)}
                              </pre>
                            )}
                          </div>
                        )}

                        {/* Tools, Confidence & Sources */}
                        {(msg.tools_used?.length > 0 || msg.confidence !== null || msg.sources?.length > 0) && (
                          <div className="pt-2 border-t border-slate-200/80 space-y-2">
                            {msg.tools_used && msg.tools_used.length > 0 && (
                              <div className="flex flex-wrap gap-1.5">
                                {msg.tools_used.map((t, i) => (
                                  <ToolBadge key={`${t}-${i}`} tool={t} />
                                ))}
                              </div>
                            )}
                            {msg.confidence !== null && msg.confidence !== undefined && (
                              <ConfidenceBar score={msg.confidence} />
                            )}
                            {msg.sources && msg.sources.length > 0 && (
                              <SourcesList sources={msg.sources} />
                            )}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )
              })
            )}
          </div>

          <ChatInput onSend={handleSend} loading={loading} />
        </div>
      </div>
    </PageContainer>
  )
}

export default function ResearchPage() {
  return (
    <AuthGuard>
      <ResearchWorkspaceContent />
    </AuthGuard>
  )
}
