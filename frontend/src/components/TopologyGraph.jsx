import React, { useMemo, useState } from 'react'
import { Network } from 'lucide-react'

export default function TopologyGraph({ workers, coordinator }) {
  const [selectedId, setSelectedId] = useState(null)

  const layout = useMemo(() => {
    const cx = 260
    const cy = 140
    const radiusX = 180
    const radiusY = 98
    const count = workers.length
    const nodes = workers.map((w, idx) => {
      const angle = (2 * Math.PI * idx) / Math.max(1, count) - Math.PI / 2
      return {
        worker: w,
        x: cx + radiusX * Math.cos(angle),
        y: cy + radiusY * Math.sin(angle),
      }
    })
    return { cx, cy, nodes }
  }, [workers])

  const selected = workers.find((w) => w.worker_id === selectedId) || null

  return (
    <div className="panel flex h-full flex-col p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Network className="h-4 w-4 text-mesh-cyan" />
          <h2 className="text-sm font-semibold text-white">Network Topology</h2>
        </div>
        <span className="font-mono text-[11px] text-slate-400">
          {coordinator?.host}:{coordinator?.port}
        </span>
      </div>

      {workers.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center rounded-lg border border-dashed border-slate-800 bg-navy-950/50 py-10 text-center">
          <Network className="mb-2 h-8 w-8 text-slate-600" />
          <p className="text-sm font-medium text-slate-300">No workers connected yet</p>
          <p className="mt-1 max-w-xs text-xs text-slate-500">
            Run <code className="font-mono text-mesh-cyan">start.bat</code> or start{' '}
            <code className="font-mono text-mesh-cyan">python worker/worker.py</code> to join the mesh.
          </p>
        </div>
      ) : (
        <div className="relative flex-1 overflow-hidden rounded-lg border border-slate-800/70 bg-navy-950/60">
          <svg viewBox="0 0 520 280" className="h-64 w-full select-none">
            <defs>
              <radialGradient id="coordGlow" cx="50%" cy="50%" r="50%">
                <stop offset="0%" stopColor="#8b5cf6" stopOpacity="0.45" />
                <stop offset="100%" stopColor="#8b5cf6" stopOpacity="0" />
              </radialGradient>
            </defs>

            {/* Subtle grid */}
            <pattern id="meshGrid" width="24" height="24" patternUnits="userSpaceOnUse">
              <path d="M 24 0 L 0 0 0 24" fill="none" stroke="rgba(148,163,184,0.05)" strokeWidth="1" />
            </pattern>
            <rect width="520" height="280" fill="url(#meshGrid)" />

            {/* Edges */}
            {layout.nodes.map(({ worker, x, y }) => {
              const online = worker.status === 'online'
              const busy = online && worker.active_tasks > 0
              const stroke = busy ? '#22d3ee' : online ? '#8b5cf6' : '#334155'
              return (
                <line
                  key={`edge-${worker.worker_id}`}
                  x1={layout.cx}
                  y1={layout.cy}
                  x2={x}
                  y2={y}
                  stroke={stroke}
                  strokeOpacity={online ? 0.85 : 0.4}
                  strokeWidth={busy ? 2.5 : 1.5}
                  strokeDasharray={online ? (busy ? '6 3' : undefined) : '4 4'}
                />
              )
            })}

            {/* Center Coordinator Node */}
            <g>
              <circle cx={layout.cx} cy={layout.cy} r="50" fill="url(#coordGlow)" />
              <circle cx={layout.cx} cy={layout.cy} r="30" fill="#111c34" stroke="#8b5cf6" strokeWidth="2" />
              <text x={layout.cx} y={layout.cy - 2} textAnchor="middle" fill="#ffffff" fontSize="10" fontWeight="700">
                MESH
              </text>
              <text x={layout.cx} y={layout.cy + 10} textAnchor="middle" fill="#22d3ee" fontSize="8" fontFamily="monospace">
                HUB
              </text>
            </g>

            {/* Worker Nodes */}
            {layout.nodes.map(({ worker, x, y }) => {
              const online = worker.status === 'online'
              const isSelected = selectedId === worker.worker_id
              const fillStroke = !online ? '#475569' : worker.active_tasks > 0 ? '#22d3ee' : '#10b981'
              return (
                <g
                  key={worker.worker_id}
                  onClick={() => setSelectedId(isSelected ? null : worker.worker_id)}
                  className="cursor-pointer"
                >
                  <circle
                    cx={x}
                    cy={y}
                    r={isSelected ? 27 : 23}
                    fill="#0c1528"
                    stroke={fillStroke}
                    strokeWidth={isSelected ? 3 : 2}
                  />
                  <text
                    x={x}
                    y={y - 2}
                    textAnchor="middle"
                    fill={online ? '#f8fafc' : '#94a3b8'}
                    fontSize="8.5"
                    fontWeight="600"
                    fontFamily="monospace"
                  >
                    {worker.worker_id.length > 10 ? worker.worker_id.slice(-8) : worker.worker_id}
                  </text>
                  <text
                    x={x}
                    y={y + 9}
                    textAnchor="middle"
                    fill={online ? '#22d3ee' : '#64748b'}
                    fontSize="7.5"
                    fontFamily="monospace"
                  >
                    {online ? `${worker.cpu_percent.toFixed(0)}% CPU` : 'OFFLINE'}
                  </text>
                </g>
              )
            })}
          </svg>

          {selected && (
            <div className="border-t border-slate-800 bg-navy-900/95 px-3 py-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-mono font-semibold text-white">{selected.worker_id}</div>
                <span
                  className={`badge ${
                    selected.status === 'online'
                      ? 'bg-emerald-500/15 text-emerald-300'
                      : 'bg-slate-700/60 text-slate-400'
                  }`}
                >
                  {selected.status}
                </span>
              </div>
              <div className="mt-1 grid grid-cols-2 gap-x-4 gap-y-0.5 text-[11px] text-slate-400 sm:grid-cols-4">
                <span>Host: <b className="text-slate-200">{selected.hostname}</b></span>
                <span>Cores: <b className="font-mono text-slate-200">{selected.logical_cores}</b></span>
                <span>RAM: <b className="font-mono text-slate-200">{selected.ram_percent.toFixed(1)}%</b></span>
                <span>Score: <b className="font-mono text-mesh-cyan">{selected.resource_score.toFixed(1)}</b></span>
                <span>Mode: <b className="text-slate-200">{selected.deployment_mode}</b></span>
                <span>Active: <b className="font-mono text-slate-200">{selected.active_tasks}/{selected.max_concurrency}</b></span>
                <span>Done: <b className="font-mono text-emerald-300">{selected.completed_tasks}</b></span>
                <span>Avg Lat: <b className="font-mono text-slate-200">{selected.avg_latency_ms.toFixed(1)} ms</b></span>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
