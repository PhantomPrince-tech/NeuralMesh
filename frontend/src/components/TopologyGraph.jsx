import React, { useMemo, useRef, useState } from 'react'
import { Network, RotateCcw, ZoomIn, ZoomOut } from 'lucide-react'

export default function TopologyGraph({ workers, coordinator, dispatchPulses = [], expanded = false }) {
  const [selectedId, setSelectedId] = useState(null)
  const [hoveredId, setHoveredId] = useState(null)
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const dragRef = useRef(null)

  const activePulseWorkers = useMemo(() => {
    const set = new Set()
    for (const p of dispatchPulses || []) {
      if (p?.worker_id) set.add(p.worker_id)
    }
    return set
  }, [dispatchPulses])

  const layout = useMemo(() => {
    const cx = 320
    const cy = 190
    const rx = 212
    const ry = 118
    const n = workers.length
    const nodes = workers.map((w, idx) => {
      const angle = (2 * Math.PI * idx) / Math.max(1, n) - Math.PI / 2
      const x = cx + rx * Math.cos(angle)
      const y = cy + ry * Math.sin(angle)
      // Gentle quadratic curve control point perpendicular to center-node line
      const mx = (cx + x) / 2
      const my = (cy + y) / 2
      const dx = x - cx
      const dy = y - cy
      const curveOffset = 0.14
      const qx = mx - dy * curveOffset
      const qy = my + dx * curveOffset
      return {
        worker: w,
        x,
        y,
        pathD: `M ${cx} ${cy} Q ${qx.toFixed(1)} ${qy.toFixed(1)} ${x.toFixed(1)} ${y.toFixed(1)}`,
      }
    })
    return { cx, cy, nodes }
  }, [workers])

  const selected = workers.find((w) => w.worker_id === selectedId) || null
  const hovered = workers.find((w) => w.worker_id === hoveredId) || null

  const onMouseDown = (e) => {
    dragRef.current = { x: e.clientX - pan.x, y: e.clientY - pan.y }
  }
  const onMouseMove = (e) => {
    if (!dragRef.current) return
    setPan({ x: e.clientX - dragRef.current.x, y: e.clientY - dragRef.current.y })
  }
  const onMouseUp = () => {
    dragRef.current = null
  }

  return (
    <div className="nm-card flex h-full flex-col p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[var(--nm-text)]">Network Topology</h3>
          <p className="text-[11px] text-[var(--nm-text-secondary)]">
            {coordinator?.host}:{coordinator?.port} · Packets animate only on live task dispatch
          </p>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(1.8, Number((z + 0.15).toFixed(2))))}
            className="nm-btn-secondary !p-1.5"
            title="Zoom in"
            aria-label="Zoom in"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(0.65, Number((z - 0.15).toFixed(2))))}
            className="nm-btn-secondary !p-1.5"
            title="Zoom out"
            aria-label="Zoom out"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => {
              setZoom(1)
              setPan({ x: 0, y: 0 })
            }}
            className="nm-btn-secondary !p-1.5"
            title="Reset view"
            aria-label="Reset view"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {workers.length === 0 ? (
        <div className="flex min-h-[240px] flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/50 p-6 text-center">
          <Network className="mb-2 h-8 w-8 text-[var(--nm-text-muted)]" />
          <p className="text-sm font-medium text-[var(--nm-text)]">No workers connected</p>
          <p className="mt-1 max-w-xs text-xs text-[var(--nm-text-secondary)]">
            Start local workers with <code className="font-mono text-[var(--nm-blue)]">start.bat</code> or connect a
            LAN worker to visualize the mesh topology.
          </p>
        </div>
      ) : (
        <div
          className={`relative flex-1 overflow-hidden rounded-xl border border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/40 ${
            expanded ? 'h-[540px] min-h-[540px]' : 'h-[390px] min-h-[390px]'
          }`}
          onMouseDown={onMouseDown}
          onMouseMove={onMouseMove}
          onMouseUp={onMouseUp}
          onMouseLeave={onMouseUp}
        >
          <svg
            viewBox="0 0 640 380"
            className="h-full w-full cursor-grab select-none active:cursor-grabbing"
          >
            <defs>
              <pattern id="nmDots" width="24" height="24" patternUnits="userSpaceOnUse">
                <circle cx="1.5" cy="1.5" r="1" fill="currentColor" className="text-slate-300 dark:text-slate-700" />
              </pattern>
            </defs>
            <rect width="640" height="380" fill="url(#nmDots)" />

            <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`} style={{ transformOrigin: '320px 190px' }}>
              {/* Curved edges */}
              {layout.nodes.map(({ worker, pathD }) => {
                const online = worker.status === 'online'
                const isActive = online && (worker.active_tasks > 0 || activePulseWorkers.has(worker.worker_id))
                return (
                  <g key={`edge-${worker.worker_id}`}>
                    <path
                      d={pathD}
                      fill="none"
                      stroke={isActive ? '#2563EB' : online ? '#94A3B8' : '#FCA5A5'}
                      strokeOpacity={online ? 0.55 : 0.65}
                      strokeWidth={isActive ? 2.4 : 1.6}
                      strokeDasharray={!online ? '4 4' : undefined}
                      style={{ transition: 'stroke 0.25s ease, stroke-width 0.25s ease' }}
                    />
                    {isActive && (
                      <path
                        d={pathD}
                        fill="none"
                        stroke="#2563EB"
                        strokeWidth="3"
                        strokeLinecap="round"
                        className="nm-edge-active"
                      />
                    )}
                  </g>
                )
              })}

              {/* Central Coordinator Node */}
              <g>
                <circle cx={layout.cx} cy={layout.cy} r="56" fill="var(--nm-blue-soft)" stroke="#2563EB" strokeOpacity="0.28" strokeWidth="1.5" />
                <circle cx={layout.cx} cy={layout.cy} r="45" fill="var(--nm-surface)" stroke="#2563EB" strokeWidth="2.8" />
                <text x={layout.cx} y={layout.cy - 2} textAnchor="middle" fill="var(--nm-text)" fontSize="12" fontWeight="700">
                  NeuralMesh
                </text>
                <text x={layout.cx} y={layout.cy + 12} textAnchor="middle" fill="#2563EB" fontSize="8.8" fontWeight="700" letterSpacing="0.5">
                  COORDINATOR
                </text>
              </g>

              {/* Worker Nodes with SVG CPU Utilization Ring */}
              {layout.nodes.map(({ worker, x, y }) => {
                const online = worker.status === 'online'
                const isSelected = selectedId === worker.worker_id
                const isActive = online && (worker.active_tasks > 0 || activePulseWorkers.has(worker.worker_id))
                const radius = 42
                const circumference = 2 * Math.PI * radius
                const cpuPct = online ? Math.max(0, Math.min(100, worker.cpu_percent || 0)) : 0
                const dashOffset = circumference * (1 - cpuPct / 100)
                const ringColor = !online ? '#EF4444' : isActive ? '#2563EB' : '#10B981'

                return (
                  <g
                    key={worker.worker_id}
                    transform={`translate(${x}, ${y})`}
                    onClick={(e) => {
                      e.stopPropagation()
                      setSelectedId(isSelected ? null : worker.worker_id)
                    }}
                    onMouseEnter={() => setHoveredId(worker.worker_id)}
                    onMouseLeave={() => setHoveredId(null)}
                    className="cursor-pointer"
                  >
                    {/* Background ring */}
                    <circle r={radius} fill="var(--nm-surface)" stroke="var(--nm-border)" strokeWidth="4.5" />
                    {/* Real CPU ring */}
                    {online && (
                      <circle
                        r={radius}
                        fill="none"
                        stroke={ringColor}
                        strokeWidth="4.5"
                        strokeLinecap="round"
                        strokeDasharray={circumference}
                        strokeDashoffset={dashOffset}
                        transform="rotate(-90)"
                        style={{ transition: 'stroke-dashoffset 0.35s ease' }}
                      />
                    )}
                    {isSelected && (
                      <circle r={radius + 6} fill="none" stroke="#2563EB" strokeWidth="1.8" strokeDasharray="4 3" />
                    )}
                    {/* Online/Offline status dot */}
                    <circle
                      cx="30"
                      cy="-30"
                      r="6"
                      fill={online ? '#10B981' : '#EF4444'}
                      stroke="var(--nm-surface)"
                      strokeWidth="2.2"
                    />
                    <text
                      y="-3"
                      textAnchor="middle"
                      fill="var(--nm-text)"
                      fontSize="10.5"
                      fontWeight="700"
                    >
                      {worker.worker_id.length > 14 ? worker.worker_id.slice(-12) : worker.worker_id}
                    </text>
                    <text
                      y="11"
                      textAnchor="middle"
                      fill={online ? 'var(--nm-text-secondary)' : '#EF4444'}
                      fontSize="9.5"
                      fontWeight="600"
                    >
                      {online ? `${cpuPct.toFixed(0)}% CPU` : 'OFFLINE'}
                    </text>
                    <text
                      y={radius + 16}
                      textAnchor="middle"
                      fill="var(--nm-text-secondary)"
                      fontSize="9.5"
                      fontWeight="600"
                    >
                      {worker.deployment_mode === 'lan-distributed' ? 'LAN Node' : 'Local Process'}
                    </text>
                  </g>
                )
              })}
            </g>
          </svg>

          {/* Hover Tooltip */}
          {hovered && !selected && (
            <div className="pointer-events-none absolute left-3 top-3 rounded-lg border border-[var(--nm-border)] bg-[var(--nm-surface)] px-3 py-2 text-[11px] shadow-md">
              <div className="font-semibold text-[var(--nm-text)]">{hovered.worker_id}</div>
              <div className="text-[var(--nm-text-secondary)]">
                {hovered.deployment_mode === 'lan-distributed' ? 'LAN Node' : 'Local Process'} · {hovered.status}
              </div>
              <div className="mt-1 tabular-nums text-[var(--nm-text-secondary)]">
                Host CPU: <b className="text-[var(--nm-text)]">{hovered.cpu_percent.toFixed(1)}%</b> · Host RAM:{' '}
                <b className="text-[var(--nm-text)]">{hovered.ram_percent.toFixed(1)}%</b>
              </div>
            </div>
          )}

          {/* Legend */}
          <div className="absolute bottom-2.5 left-3 flex flex-wrap items-center gap-3 rounded-lg border border-[var(--nm-border)] bg-[var(--nm-surface)]/95 px-2.5 py-1 text-[10px] text-[var(--nm-text-secondary)]">
            <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-emerald-500" /> Online</span>
            <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-blue-600" /> Dispatching</span>
            <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-rose-500" /> Offline</span>
          </div>
        </div>
      )}

      {/* Selected Worker Drawer */}
      {selected && (
        <div className="mt-3 rounded-xl border border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/60 p-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="font-semibold text-[var(--nm-text)]">{selected.worker_id}</span>
              <span className="ml-2 text-[11px] text-[var(--nm-text-secondary)]">
                {selected.hostname} · {selected.deployment_mode === 'lan-distributed' ? 'LAN Node' : 'Local Process (shared host)'}
              </span>
            </div>
            <span
              className={`nm-badge ${
                selected.status === 'online'
                  ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'
                  : 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300'
              }`}
            >
              {selected.status}
            </span>
          </div>
          <div className="mt-2 grid grid-cols-2 gap-2 text-[11px] text-[var(--nm-text-secondary)] sm:grid-cols-4">
            <span>Host CPU: <b className="tabular-nums text-[var(--nm-text)]">{selected.cpu_percent.toFixed(1)}%</b></span>
            <span>Host RAM: <b className="tabular-nums text-[var(--nm-text)]">{selected.ram_percent.toFixed(1)}%</b></span>
            <span>Completed: <b className="tabular-nums text-[var(--nm-text)]">{selected.completed_tasks}</b></span>
            <span>Avg Lat: <b className="tabular-nums text-[var(--nm-text)]">{selected.avg_latency_ms.toFixed(1)} ms</b></span>
            {selected.process_pid != null && (
              <span>PID: <b className="tabular-nums text-[var(--nm-text)]">{selected.process_pid}</b></span>
            )}
            {selected.process_ram_mb != null && (
              <span>Process RSS: <b className="tabular-nums text-[var(--nm-text)]">{selected.process_ram_mb.toFixed(1)} MB</b></span>
            )}
            <span>Active: <b className="tabular-nums text-[var(--nm-text)]">{selected.active_tasks}/{selected.max_concurrency}</b></span>
            <span>Score: <b className="tabular-nums text-[var(--nm-blue)]">{selected.resource_score.toFixed(1)}</b></span>
          </div>
        </div>
      )}
    </div>
  )
}
