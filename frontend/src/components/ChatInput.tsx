'use client'

import { useState, useRef, KeyboardEvent } from 'react'
import { Send, Loader2 } from 'lucide-react'
import { AppIcon } from './branding'
import { motion } from 'framer-motion'

interface ChatInputProps {
  onSend: (query: string) => void
  loading: boolean
}

export function ChatInput({ onSend, loading }: ChatInputProps) {
  const [value, setValue] = useState('')
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  const canSend = value.trim().length > 0 && !loading

  const handleSend = () => {
    if (!canSend) return
    onSend(value.trim())
    setValue('')
    if (textareaRef.current) textareaRef.current.style.height = 'auto'
  }

  const handleKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const handleInput = () => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`
  }

  return (
    <div className="shrink-0 w-full bg-gradient-to-t from-slate-50 via-slate-50/90 to-transparent pt-8 pb-5 px-4 z-30">
      <div className="max-w-4xl mx-auto">
        <motion.div 
          className="relative flex items-end gap-3 rounded-2xl p-2 pl-4
            bg-white border border-slate-200 shadow-md shadow-slate-900/5
            focus-within:border-violet-600 focus-within:ring-2 focus-within:ring-violet-100
            transition-all duration-200 ease-out"
          initial={{ y: 12, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ duration: 0.35, ease: "easeOut" }}
        >
          <div className="shrink-0 mb-2.5 ml-0.5 text-violet-700 p-1">
            <AppIcon name="research" size="sm" />
          </div>
          
          <textarea
            id="query-input"
            ref={textareaRef}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            onInput={handleInput}
            onKeyDown={handleKey}
            disabled={loading}
            rows={1}
            placeholder="Ask anything..."
            className="flex-1 max-h-[180px] bg-transparent text-sm text-slate-900 placeholder-slate-400
              resize-none outline-none overflow-y-auto my-2.5 leading-relaxed
              disabled:opacity-50"
            style={{ minHeight: '24px' }}
          />

          <motion.button
            whileHover={canSend ? { scale: 1.04 } : {}}
            whileTap={canSend ? { scale: 0.96 } : {}}
            onClick={handleSend}
            disabled={!canSend}
            className={`shrink-0 w-10 h-10 rounded-xl flex items-center justify-center transition-all duration-200 mb-0.5 mr-0.5
              ${canSend ? 'bg-violet-700 hover:bg-violet-800 text-white shadow-sm' : 'bg-slate-100 text-slate-400 cursor-not-allowed'}`}
          >
            {loading ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Send className="w-4 h-4" />
            )}
          </motion.button>
        </motion.div>

        <p className="text-center text-[11px] text-slate-400 mt-3 font-medium">
          AI agents can make mistakes. Always verify the provided sources.
        </p>
      </div>
    </div>
  )
}
