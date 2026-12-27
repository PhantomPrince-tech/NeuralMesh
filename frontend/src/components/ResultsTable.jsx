import React from 'react'
import { Download, Table2 } from 'lucide-react'
import { getExportUrl } from '../api'

export default function ResultsTable({ results, selectedJob }) {
  return (
    <div className="panel flex flex-col p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Table2 className="h-4 w-4 text-mesh-cyan" />
          <h2 className="text-sm font-semibold text-white">
            {selectedJob ? `Inference Results — ${selectedJob.name}` : 'Recent Inference Results'}
          </h2>
        </div>
        <div className="flex items-center gap-2">
          <span className="font-mono text-[11px] text-slate-400">{results.length} row(s)</span>
          {selectedJob && (
            <a
              href={getExportUrl(selectedJob.job_id)}
              className="inline-flex items-center gap-1 rounded-md border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-1 text-[11px] font-medium text-mesh-cyan hover:bg-cyan-500/20"
            >
              <Download className="h-3 w-3" />
              Download CSV
            </a>
          )}
        </div>
      </div>

      {results.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-800 py-8 text-center text-xs text-slate-500">
          No inference results yet. Completed sentiment classifications will stream here in real time.
        </div>
      ) : (
        <div className="max-h-96 overflow-auto rounded-lg border border-slate-800/70">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-navy-900 text-[10px] uppercase tracking-wider text-slate-400">
              <tr className="border-b border-slate-800">
                <th className="px-3 py-2">Text Sample</th>
                <th className="px-3 py-2">Sentiment</th>
                <th className="px-3 py-2">Confidence</th>
                <th className="px-3 py-2">State</th>
                <th className="px-3 py-2">Worker</th>
                <th className="px-3 py-2 text-right">Latency</th>
                <th className="px-3 py-2 text-right">Try</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/50">
              {results.map((row) => {
                const isPos = row.label === 'POSITIVE'
                const isNeg = row.label === 'NEGATIVE'
                const confPct = row.confidence != null ? row.confidence * 100 : null
                return (
                  <tr key={row.task_id} className="hover:bg-navy-800/40">
                    <td className="max-w-md px-3 py-2 text-slate-200">
                      <div className="line-clamp-2">{row.text}</div>
                      {row.error && <div className="mt-0.5 text-[10px] text-rose-400">{row.error}</div>}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {row.label ? (
                        <span
                          className={`badge ${
                            isPos
                              ? 'bg-emerald-500/15 text-emerald-300'
                              : isNeg
                                ? 'bg-rose-500/15 text-rose-300'
                                : 'bg-slate-700 text-slate-300'
                          }`}
                        >
                          {row.label}
                        </span>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {confPct != null ? (
                        <div className="flex items-center gap-2">
                          <div className="h-1.5 w-14 overflow-hidden rounded-full bg-slate-800">
                            <div
                              className={`h-full rounded-full ${isPos ? 'bg-emerald-400' : 'bg-rose-400'}`}
                              style={{ width: `${Math.min(100, confPct)}%` }}
                            />
                          </div>
                          <span className="font-mono text-[11px] text-slate-300">{confPct.toFixed(1)}%</span>
                        </div>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap font-mono text-[10px]">
                      <span
                        className={
                          row.state === 'completed'
                            ? 'text-emerald-400'
                            : row.state === 'failed'
                              ? 'text-rose-400'
                              : row.state === 'retrying'
                                ? 'text-amber-300'
                                : 'text-mesh-cyan'
                        }
                      >
                        {row.state}
                      </span>
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap font-mono text-[11px] text-slate-400">
                      {row.worker_id || '—'}
                    </td>
                    <td className="px-3 py-2 text-right whitespace-nowrap font-mono text-[11px] text-slate-300">
                      {row.execution_time_ms != null ? `${row.execution_time_ms.toFixed(1)} ms` : '—'}
                    </td>
                    <td className="px-3 py-2 text-right whitespace-nowrap font-mono text-[11px] text-slate-400">
                      {row.attempts}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
