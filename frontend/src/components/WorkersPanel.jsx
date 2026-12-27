import React from 'react'
import { Server } from 'lucide-react'

function UsageBar({ value, colorClass }) {
  const clamped = Math.max(0, Math.min(100, value || 0))
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-800">
        <div className={`h-full rounded-full ${colorClass}`} style={{ width: `${clamped}%` }} />
      </div>
      <span className="w-10 text-right font-mono text-[11px] text-slate-300">{clamped.toFixed(0)}%</span>
    </div>
  )
}

export default function WorkersPanel({ workers }) {
  return (
    <div className="panel flex h-full flex-col p-4">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Server className="h-4 w-4 text-mesh-purple" />
          <h2 className="text-sm font-semibold text-white">Connected Worker Nodes</h2>
        </div>
        <span className="font-mono text-[11px] text-slate-400">
          {workers.filter((w) => w.status === 'online').length} online / {workers.length} known
        </span>
      </div>

      {workers.length === 0 ? (
        <div className="flex flex-1 items-center justify-center rounded-lg border border-dashed border-slate-800 py-8 text-xs text-slate-500">
          Waiting for worker heartbeats...
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-500">
                <th className="pb-2 pr-3">Node</th>
                <th className="pb-2 pr-3">Status</th>
                <th className="pb-2 pr-3">Mode</th>
                <th className="pb-2 pr-3">CPU</th>
                <th className="pb-2 pr-3">RAM</th>
                <th className="pb-2 pr-3 text-right">Score</th>
                <th className="pb-2 pr-3 text-right">Done</th>
                <th className="pb-2 text-right">Avg ms</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {workers.map((w) => {
                const online = w.status === 'online'
                return (
                  <tr key={w.worker_id} className="hover:bg-navy-800/40">
                    <td className="py-2 pr-3">
                      <div className="font-mono font-medium text-white">{w.worker_id}</div>
                      <div className="text-[10px] text-slate-500">
                        {w.hostname} · {w.logical_cores}c · {w.total_ram_gb.toFixed(1)}G
                      </div>
                    </td>
                    <td className="py-2 pr-3">
                      <span
                        className={`badge ${
                          online
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : 'bg-rose-500/15 text-rose-300'
                        }`}
                      >
                        <span className={`h-1.5 w-1.5 rounded-full ${online ? 'bg-emerald-400' : 'bg-rose-400'}`} />
                        {online ? (w.active_tasks > 0 ? 'busy' : 'online') : 'offline'}
                      </span>
                    </td>
                    <td className="py-2 pr-3">
                      <span className="font-mono text-[10px] text-slate-400">
                        {w.deployment_mode === 'lan-distributed' ? 'LAN' : 'Local MP'}
                      </span>
                    </td>
                    <td className="py-2 pr-3">
                      <UsageBar
                        value={online ? w.cpu_percent : 0}
                        colorClass={w.cpu_percent > 85 ? 'bg-rose-500' : 'bg-mesh-cyan'}
                      />
                    </td>
                    <td className="py-2 pr-3">
                      <UsageBar
                        value={online ? w.ram_percent : 0}
                        colorClass={w.ram_percent > 85 ? 'bg-amber-500' : 'bg-mesh-purple'}
                      />
                    </td>
                    <td className="py-2 pr-3 text-right font-mono text-mesh-cyan">
                      {online ? w.resource_score.toFixed(1) : '—'}
                    </td>
                    <td className="py-2 pr-3 text-right font-mono text-emerald-300">{w.completed_tasks}</td>
                    <td className="py-2 text-right font-mono text-slate-300">
                      {w.completed_tasks > 0 ? w.avg_latency_ms.toFixed(1) : '—'}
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
