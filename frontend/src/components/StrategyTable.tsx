export function StrategyTable({ actions }: { actions: any[] }) {
  if (!actions || actions.length === 0) {
    return (
      <div className="text-slate-500 py-8 text-center bg-slate-50 rounded-2xl border border-slate-200 text-xs">
        No actions recommended.
      </div>
    )
  }

  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200">
      <table className="w-full text-left border-collapse">
        <thead>
          <tr className="border-b border-slate-200 bg-slate-50 text-slate-500 text-xs uppercase tracking-wider">
            <th className="py-3.5 px-4 font-semibold">Column</th>
            <th className="py-3.5 px-4 font-semibold">Action</th>
            <th className="py-3.5 px-4 font-semibold max-w-md">Reasoning</th>
            <th className="py-3.5 px-4 font-semibold text-right">Confidence</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 bg-white">
          {actions.map((act, i) => (
            <tr key={i} className="hover:bg-slate-50/80 transition-colors">
              <td className="py-3.5 px-4 font-mono text-xs font-semibold text-indigo-700">{act.column}</td>
              <td className="py-3.5 px-4">
                <span className="px-2.5 py-1 bg-indigo-50 text-indigo-700 rounded-full text-xs font-semibold border border-indigo-200/80">
                  {act.action}
                </span>
              </td>
              <td className="py-3.5 px-4 text-slate-600 max-w-md text-xs leading-relaxed">
                {act.reason}
              </td>
              <td className="py-3.5 px-4 text-right">
                <div className="flex items-center justify-end gap-2">
                  <div className="w-16 h-2 bg-slate-100 rounded-full overflow-hidden border border-slate-200/70">
                    <div 
                      className="h-full bg-gradient-to-r from-indigo-500 to-emerald-500 rounded-full" 
                      style={{ width: `${Math.round((act.confidence ?? 0) * 100)}%` }}
                    />
                  </div>
                  <span className="text-xs font-bold text-slate-700 w-9">{Math.round((act.confidence ?? 0) * 100)}%</span>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
