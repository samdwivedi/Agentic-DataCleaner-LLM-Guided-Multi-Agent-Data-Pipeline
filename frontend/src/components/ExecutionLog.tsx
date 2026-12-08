import { CheckCircle2, XCircle, ArrowRight } from 'lucide-react'

export function ExecutionLog({ logs }: { logs: any[] }) {
  if (!logs || logs.length === 0) {
    return (
      <div className="text-slate-500 py-8 text-center bg-slate-50 rounded-2xl border border-slate-200 text-xs">
        No execution logs found.
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {logs.map((log, i) => {
        const status = String(log.execution_status ?? 'success').toLowerCase()
        const isSuccess = status === 'success'
        return (
          <div key={i} className="bg-slate-50/70 border border-slate-200 rounded-2xl p-5 hover:border-slate-300 transition-colors">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-3">
                {isSuccess ? (
                  <CheckCircle2 className="text-emerald-600 w-5 h-5 shrink-0" />
                ) : (
                  <XCircle className="text-rose-600 w-5 h-5 shrink-0" />
                )}
                <h4 className="font-semibold text-slate-900 flex items-center gap-2 text-sm">
                  <span className="font-mono text-indigo-700">{log.column ?? log.step ?? 'dataset'}</span>
                  <span className="text-slate-400 text-sm px-1">›</span>
                  <span className="text-slate-700">{log.action ?? log.message ?? 'action'}</span>
                </h4>
              </div>
              <span className={`text-[11px] font-semibold px-2.5 py-1 rounded-full border ${
                isSuccess ? 'bg-emerald-50 text-emerald-700 border-emerald-200' : 'bg-rose-50 text-rose-700 border-rose-200'
              }`}>
                {status.toUpperCase()}
              </span>
            </div>
            
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mt-4 bg-white rounded-xl p-4 border border-slate-200/80">
              <div>
                <p className="text-[11px] text-slate-500 uppercase tracking-wider mb-2 font-semibold">Impact</p>
                <div className="flex gap-6">
                  <div>
                    <p className="text-xl font-bold text-slate-900">{log.rows_affected ?? 0}</p>
                    <p className="text-xs text-slate-500">Rows</p>
                  </div>
                  <div>
                    <p className="text-xl font-bold text-indigo-600">{log.values_changed ?? 0}</p>
                    <p className="text-xs text-slate-500">Values</p>
                  </div>
                </div>
              </div>
              
              {(log.before_state && log.after_state) && (
                <div>
                  <p className="text-[11px] text-slate-500 uppercase tracking-wider mb-2 font-semibold">Distribution Shift</p>
                  <div className="flex items-center gap-3">
                    <div className="text-xs">
                      <span className="text-slate-500 inline-block w-10">Null:</span>
                      <span className="text-rose-600 font-mono font-semibold">{log.before_state.null_count ?? '-'}</span>
                      <ArrowRight className="inline w-3 h-3 text-slate-400 mx-1.5" />
                      <span className="text-emerald-600 font-mono font-semibold">{log.after_state.null_count ?? '-'}</span>
                    </div>
                  </div>
                  {log.before_state.mean !== undefined && log.after_state.mean !== undefined && (
                    <div className="flex items-center gap-3 mt-1.5">
                      <div className="text-xs">
                        <span className="text-slate-500 inline-block w-10">Mean:</span>
                        <span className="text-slate-700 font-mono">{log.before_state.mean?.toFixed(2) ?? '-'}</span>
                        <ArrowRight className="inline w-3 h-3 text-slate-400 mx-1.5" />
                        <span className="text-slate-700 font-mono">{log.after_state.mean?.toFixed(2) ?? '-'}</span>
                      </div>
                    </div>
                  )}
                </div>
              )}
              
              {log.error_message && (
                <div className="col-span-2 mt-2 text-xs text-rose-700 bg-rose-50 p-3 rounded-lg border border-rose-200">
                  {log.error_message}
                </div>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
