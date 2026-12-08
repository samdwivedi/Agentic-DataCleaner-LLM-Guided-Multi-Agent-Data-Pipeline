'use client'

import { useState } from 'react'
import { Copy, Check, Clock, Sparkles } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Message } from '@/lib/api'
import { ToolBadge } from './ToolBadge'
import { SourcesList } from './SourcesList'
import { ConfidenceBar } from './ConfidenceBar'
import { motion } from 'framer-motion'

interface ChatBubbleProps {
  message: Message
}

function formatTime(iso: string) {
  try { return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) } 
  catch { return '' }
}

export function ChatBubble({ message }: ChatBubbleProps) {
  const isUser = message.role === 'user'
  const [copied, setCopied] = useState(false)

  const handleCopy = async () => {
    await navigator.clipboard.writeText(message.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  if (isUser) {
    return (
      <motion.div 
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3, ease: "easeOut" }}
        className="flex justify-end w-full"
      >
        <div className="max-w-[80%] flex flex-col items-end group">
          <div className="px-5 py-3.5 rounded-2xl rounded-tr-sm text-[15px] leading-relaxed
              bg-indigo-600 text-white shadow-sm"
          >
            {message.content}
          </div>
          <div className="opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-end gap-1.5 mt-1.5 pr-1">
            <Clock className="w-3 h-3 text-slate-400" />
            <span suppressHydrationWarning className="text-[11px] text-slate-400 font-medium">{formatTime(message.created_at)}</span>
          </div>
        </div>
      </motion.div>
    )
  }

  return (
    <motion.div 
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: "easeOut" }}
      className="flex gap-3.5 group w-full"
    >
      {/* Avatar */}
      <div className="shrink-0 mt-1">
        <div className="w-8 h-8 rounded-xl border border-indigo-200 bg-indigo-50 text-indigo-600 flex items-center justify-center shadow-2xs">
          <Sparkles className="w-4 h-4" />
        </div>
      </div>

      <div className="flex-1 min-w-0 max-w-[90%]">
        {/* Tools used */}
        {message.tools_used && message.tools_used.length > 0 && (
          <div className="flex flex-wrap gap-2 mb-2.5">
            {message.tools_used.map((t, idx) => (
              <ToolBadge key={`${t}-${idx}`} tool={t} />
            ))}
          </div>
        )}

        {/* Main Content Area */}
        <div className="glass-panel p-5 rounded-2xl rounded-tl-sm text-slate-900">
          <div className="prose max-w-none text-[15px] leading-relaxed">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {message.content}
            </ReactMarkdown>
          </div>

          <div className="mt-5 flex flex-col gap-3">
            {message.confidence !== null && message.confidence !== undefined && message.confidence > 0 && (
              <div className="max-w-sm">
                <ConfidenceBar score={message.confidence} />
              </div>
            )}

            <SourcesList sources={message.sources} />
          </div>
        </div>

        {/* Footer actions */}
        <div className="opacity-0 group-hover:opacity-100 transition-opacity flex items-center gap-4 mt-2.5 pl-1">
          <button
            onClick={handleCopy}
            title="Copy response"
            className="flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-900 transition-colors"
          >
            {copied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
            {copied ? <span className="text-emerald-600">Copied</span> : <span>Copy</span>}
          </button>

          <div className="flex items-center gap-1.5">
            <Clock className="w-3 h-3 text-slate-400" />
            <span suppressHydrationWarning className="text-[11px] text-slate-400 font-medium">{formatTime(message.created_at)}</span>
          </div>
        </div>
      </div>
    </motion.div>
  )
}

interface TypingBubbleProps {
  toolsActive: string[]
}

export function TypingBubble({ toolsActive }: TypingBubbleProps) {
  let label = 'Thinking'
  if (toolsActive.length > 0) {
    const latestTool = toolsActive[toolsActive.length - 1]
    if (latestTool === 'web_search' || latestTool === 'web_scraper') label = 'Searching the web'
    else if (latestTool === 'calculator' || latestTool === 'code_executor') label = 'Calculating'
    else if (latestTool === 'database_query') label = 'Analyzing context'
    else label = `Using ${latestTool.replace('_', ' ')}`
  }

  return (
    <div className="flex gap-3.5">
      <div className="shrink-0 mt-1">
        <div className="w-8 h-8 rounded-xl border border-indigo-200 bg-indigo-50 text-indigo-600 flex items-center justify-center shadow-2xs">
          <motion.div animate={{ rotate: 360 }} transition={{ repeat: Infinity, duration: 4, ease: "linear" }}>
            <Sparkles className="w-4 h-4" />
          </motion.div>
        </div>
      </div>
      <div className="flex flex-col gap-2.5">
        <div className="flex items-center gap-2.5 h-8">
          <span className="text-sm font-semibold text-indigo-700">{label}</span>
          <div className="flex gap-1.5 mt-0.5">
            <motion.span animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1.4, delay: 0 }} className="w-1.5 h-1.5 bg-indigo-600 rounded-full" />
            <motion.span animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1.4, delay: 0.2 }} className="w-1.5 h-1.5 bg-indigo-600 rounded-full" />
            <motion.span animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1.4, delay: 0.4 }} className="w-1.5 h-1.5 bg-indigo-600 rounded-full" />
          </div>
        </div>
        {toolsActive.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {toolsActive.map((t, i) => <ToolBadge key={`${t}-${i}`} tool={t} animated />)}
          </div>
        )}
      </div>
    </div>
  )
}
