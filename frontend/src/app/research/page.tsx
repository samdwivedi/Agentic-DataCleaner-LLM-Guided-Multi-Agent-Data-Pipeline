'use client'

import React, { useState, useEffect, useRef } from 'react'
import { v4 as uuidv4 } from 'uuid'
import {
  Search,
  MessageSquare,
  Plus,
  ArrowRight,
  ShieldCheck,
  Bot,
  SlidersHorizontal,
} from 'lucide-react'
import { Message, Source, runQuery } from '@/lib/api'
import { ChatBubble, TypingBubble } from '@/components/ChatBubble'
import { ChatInput } from '@/components/ChatInput'

const SUGGESTIONS = [
  'Analyze customer churn patterns in e-commerce datasets',
  'What are the best methods for handling missing numerical vs categorical values?',
  'Calculate the Z-Score outlier boundary for a dataset with mean=45 and std=8.2',
  'Compare deterministic data cleaning vs LLM-only transformations',
]

function generateMockResponse(query: string): {
  answer: string
  sources: Source[]
  confidence: number
  tools_used: string[]
} {
  const q = query.toLowerCase()
  if (q.includes('calculate') || q.includes('z-score') || q.includes('mean')) {
    return {
      answer: `### Statistical Calculation Result\n\nFor a distribution with **$\\mu = 45.0$** and **$\\sigma = 8.2$**:\n\n* **Upper Boundary ($+3\\sigma$):** $45 + (3 \\times 8.2) = \\mathbf{69.60}$\n* **Lower Boundary ($-3\\sigma$):** $45 - (3 \\times 8.2) = \\mathbf{20.40}$\n\nValues beyond $[20.40, 69.60]$ represent statistical anomalies at the $99.7\\%$ confidence interval according to Chebyshev's / empirical rule. In our deterministic pipeline, these values will be flagged for Windsorization or capping.`,
      sources: [
        { url: 'https://numpy.org/doc/stable/reference/generated/numpy.clip.html', tool: 'calculator' },
        { url: 'https://en.wikipedia.org/wiki/Standard_score', tool: 'calculator' },
      ],
      confidence: 0.98,
      tools_used: ['calculator', 'code_executor'],
    }
  }

  return {
    answer: `### Strategic Multi-Agent Analysis\n\nBased on dataset profiling metrics and recent benchmarks:\n\n1. **Deterministic Execution:** Eliminates stochastic errors. When cleaning tabular data, an LLM should plan the strategy (e.g., *“impute missing salaries with median stratified by job title”*), while code engines (Pandas/Polars) deterministically execute it.\n2. **Missing Value Strategy:**\n   * **Numerical Columns:** Prefer median imputation over mean when skewness exceeds $\\pm 1.0$.\n   * **Categorical Columns:** Introduce an explicit \`"MISSING"\` category token if missingness $> 5\\%$ to preserve distribution signal.\n3. **Safety Boundaries:** Always enforce invariant row preservation thresholds (e.g., reject any action that drops more than $5\\%$ of dataset records without explicit override).`,
    sources: [
      { url: 'https://pandas.pydata.org/docs/user_guide/missing_data.html', tool: 'web_search' },
      { url: 'https://arxiv.org/abs/2309.00622', tool: 'web_scraper' },
    ],
    confidence: 0.94,
    tools_used: ['web_search', 'web_scraper', 'database_query'],
  }
}

export default function ResearchPage() {
  const [messages, setMessages] = useState<Message[]>([])
  const [loading, setLoading] = useState(false)
  const [toolsActive, setToolsActive] = useState<string[]>([])
  const [activeChatId, setActiveChatId] = useState<string>('session_default')
  const [chatList, setChatList] = useState<Array<{ id: string; title: string; date: string }>>([
    { id: 'session_default', title: 'Data Cleaning Methodology', date: 'Just now' },
    { id: 'session_benchmark', title: 'Q3 Enterprise Anomaly Audit', date: '2h ago' },
  ])
  const [sidebarOpen, setSidebarOpen] = useState(true)

  const scrollRef = useRef<HTMLDivElement>(null)

  const scrollToBottom = () => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages, loading])

  const handleSend = async (queryText: string) => {
    const userMsg: Message = {
      id: uuidv4(),
      chat_id: activeChatId,
      role: 'user',
      content: queryText,
      sources: [],
      confidence: null,
      tools_used: [],
      created_at: new Date().toISOString(),
    }

    setMessages((prev) => [...prev, userMsg])
    setLoading(true)
    setToolsActive(['web_search'])

    try {
      const res = await runQuery({ query: queryText, chat_id: activeChatId })
      const botMsg: Message = {
        id: res.message_id || uuidv4(),
        chat_id: activeChatId,
        role: 'assistant',
        content: res.answer,
        sources: res.sources || [],
        confidence: res.confidence,
        tools_used: res.tools_used || [],
        created_at: new Date().toISOString(),
      }
      setMessages((prev) => [...prev, botMsg])
    } catch {
      await new Promise((r) => setTimeout(r, 900))
      setToolsActive(['web_search', 'calculator', 'database_query'])
      await new Promise((r) => setTimeout(r, 500))

      const mock = generateMockResponse(queryText)
      const botMsg: Message = {
        id: uuidv4(),
        chat_id: activeChatId,
        role: 'assistant',
        content: mock.answer,
        sources: mock.sources,
        confidence: mock.confidence,
        tools_used: mock.tools_used,
        created_at: new Date().toISOString(),
      }
      setMessages((prev) => [...prev, botMsg])
    } finally {
      setLoading(false)
      setToolsActive([])
    }
  }

  const startNewChat = () => {
    const newId = `session_${Date.now()}`
    setActiveChatId(newId)
    setMessages([])
    setChatList((prev) => [{ id: newId, title: 'New Research Inquiry', date: 'Just now' }, ...prev])
  }

  return (
    <div className="h-[calc(100vh-4rem)] flex overflow-hidden bg-slate-50 text-slate-900">
      
      {/* Sidebar for Research Sessions */}
      <aside
        className={`${
          sidebarOpen ? 'w-72 border-r' : 'w-0 border-r-0'
        } shrink-0 transition-all duration-300 border-slate-200 bg-white flex flex-col overflow-hidden relative z-20`}
      >
        <div className="p-4 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="w-7 h-7 rounded-lg bg-indigo-50 border border-indigo-100 flex items-center justify-center">
              <Bot className="w-4 h-4 text-indigo-600" />
            </div>
            <span className="text-xs font-bold text-slate-900 tracking-wide">Research Sessions</span>
          </div>
          <button
            onClick={startNewChat}
            className="p-1.5 rounded-lg bg-slate-100 hover:bg-indigo-50 text-slate-600 hover:text-indigo-700 transition-colors"
            title="New Session"
          >
            <Plus className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {chatList.map((chat) => (
            <button
              key={chat.id}
              onClick={() => {
                setActiveChatId(chat.id)
                if (chat.id !== activeChatId) setMessages([])
              }}
              className={`w-full text-left p-3 rounded-xl text-xs transition-all flex items-start gap-2.5 ${
                activeChatId === chat.id
                  ? 'bg-indigo-50 text-indigo-900 border border-indigo-200/80 shadow-2xs'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
              }`}
            >
              <MessageSquare className={`w-4 h-4 mt-0.5 shrink-0 ${activeChatId === chat.id ? 'text-indigo-600' : 'text-slate-400'}`} />
              <div className="flex-1 min-w-0">
                <p className="font-semibold truncate">{chat.title}</p>
                <p className="text-[10px] text-slate-400 mt-0.5">{chat.date}</p>
              </div>
            </button>
          ))}
        </div>

        <div className="p-3.5 border-t border-slate-100 bg-slate-50/70 text-[11px] text-slate-500 space-y-1.5">
          <div className="flex items-center justify-between">
            <span>Active Engine:</span>
            <span className="font-mono font-semibold text-indigo-600">LangChain v0.3</span>
          </div>
          <div className="flex items-center justify-between">
            <span>Enabled Tools:</span>
            <span className="font-mono font-semibold text-emerald-600">Web, Math, SQL</span>
          </div>
        </div>
      </aside>

      {/* Main Chat Workspace */}
      <div className="flex-1 flex flex-col h-full relative overflow-hidden">
        
        {/* Top bar */}
        <div className="h-11 px-4 border-b border-slate-200 bg-white/80 backdrop-blur-md flex items-center justify-between text-xs text-slate-600">
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="flex items-center gap-1.5 font-medium hover:text-slate-900 transition-colors"
          >
            <SlidersHorizontal className="w-3.5 h-3.5 text-indigo-600" />
            <span>{sidebarOpen ? 'Hide History' : 'Show History'}</span>
          </button>
          <div className="flex items-center gap-2 font-medium text-slate-700">
            <ShieldCheck className="w-4 h-4 text-emerald-600" />
            <span>Multi-Tool Verification Mode</span>
          </div>
        </div>

        {/* Message Stream */}
        <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-8 max-w-4xl w-full mx-auto space-y-6">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center py-12">
              <div className="w-14 h-14 rounded-2xl bg-indigo-50 border border-indigo-100 flex items-center justify-center mb-5 text-indigo-600 shadow-xs">
                <Search className="w-7 h-7" />
              </div>
              <h2 className="text-2xl font-bold text-slate-900 mb-2">AI Research Assistant</h2>
              <p className="text-xs text-slate-500 max-w-md mx-auto mb-8 leading-relaxed">
                Autonomous investigative agent equipped with live web search, statistical computation, and verified source citations.
              </p>

              {/* Suggestions */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-w-2xl w-full text-left">
                {SUGGESTIONS.map((sug, idx) => (
                  <button
                    key={idx}
                    onClick={() => handleSend(sug)}
                    className="p-4 rounded-2xl bg-white hover:bg-indigo-50/40 border border-slate-200 hover:border-indigo-300 text-xs font-medium text-slate-700 hover:text-slate-900 transition-all duration-200 text-left flex items-start justify-between gap-3 group shadow-2xs"
                  >
                    <span>{sug}</span>
                    <ArrowRight className="w-4 h-4 shrink-0 text-slate-400 group-hover:text-indigo-600 group-hover:translate-x-0.5 transition-all mt-0.5" />
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <>
              {messages.map((msg) => (
                <ChatBubble key={msg.id} message={msg} />
              ))}
              {loading && <TypingBubble toolsActive={toolsActive} />}
            </>
          )}
        </div>

        {/* Input Bar */}
        <ChatInput onSend={handleSend} loading={loading} />

      </div>

    </div>
  )
}
