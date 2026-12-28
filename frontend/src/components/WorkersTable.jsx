import React, { useMemo, useState } from 'react'
import { ArrowUpDown, ChevronDown, ChevronRight, Search, Server } from 'lucide-react'

function UsageBar({ value, color }) {
  const pct = Math.max(0, Math.min(100, value || 0))
  const barColor = pct >= 90 ? '#EF4444' : pct >= 75 ? '#F59E0B' : color
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-[var(--nm-surface-muted)]">
        <div
          className="h-full rounded-full transition-all duration-300"
          style={{ width: `${pct}%`, backgroundColor: barColor }}
        />
      </div>
      <span className="w-10 tabular-nums text-[11px] font-medium text-[var(--nm-text)]">{pct.toFixed(0)}%</span>
    </div>
  )
}

function fmtHeartbeat(ts) {
  if (!ts) return '—'
  const age = Math.max(0, Math.round(Date.now() / 1000 - ts))
  if (age < 2) return 'just now'
  if (age < 60) return `${age}s ago`
  return `${Math.floor(age / 60)}m ago`
}

export default function WorkersTable({ workers }) {
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [sortBy, setSortBy] = useState('worker_id')
  const [sortDir, setSortDir] = useState('asc')
  const [expandedId, setExpandedId] = useState(null)

  const toggleSort = (field) => {
    if (sortBy === field) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortBy(field)
      setSortDir('asc')
    }
  }

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    const list = (workers || []).filter((w) => {
      if (statusFilter !== 'all' && w.status !== statusFilter) return false
      if (!q) return true
      return (
        w.worker_id.toLowerCase().includes(q) ||
        w.hostname.toLowerCase().includes(q) ||
        w.deployment_mode.toLowerCase().includes(q)
      )
    })
    list.sort((a, b) => {
      const av = a[sortBy]
      const bv = b[sortBy]
      if (typeof av === 'number' && typeof bv === 'number') {
        return sortDir === 'asc' ? av - bv : bv - av
      }
      return sortDir === 'asc'
        ? String(av || '').localeCompare(String(bv || ''))
        : String(bv || '').localeCompare(String(av || ''))
    })
    return list
  }, [workers, search, statusFilter, sortBy, sortDir])

  const columns = [
    { key: 'worker_id', label: 'Worker ID' },
    { key: 'status', label: 'Status' },
    { key: 'deployment_mode', label: 'Mode' },
    { key: 'cpu_percent', label: 'Host CPU' },
    { key: 'ram_percent', label: 'Host RAM' },
    { key: 'resource_score', label: 'Score' },
    { key: 'completed_tasks', label: 'Completed' },
    { key: 'avg_latency_ms', label: 'Avg Lat' },
    { key: 'last_heartbeat', label: 'Heartbeat' },
  ]

  return (
    <div className="nm-card p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-[var(--nm-text)]">Connected Worker Nodes</h3>
          <p className="text-[11px] text-[var(--nm-text-secondary)]">
            Expand any row to compare host-level telemetry vs individual process metrics
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-[var(--nm-text-muted)]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search worker or host..."
              className="nm-input !py-1.5 !pl-8 w-44 sm:w-52"
            />
          </div>
          <div className="inline-flex rounded-lg border border-[var(--nm-border)] bg-[var(--nm-surface-muted)] p-0.5 text-[11px]">
            {['all', 'online', 'offline'].map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`rounded-md px-2.5 py-1 font-medium capitalize transition ${
                  statusFilter === st
                    ? 'bg-[var(--nm-surface)] text-[var(--nm-blue)] shadow-sm'
                    : 'text-[var(--nm-text-secondary)] hover:text-[var(--nm-text)]'
                }`}
              >
                {st}
              </button>
            ))}
          </div>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/40 py-10 text-center">
          <Server className="mb-2 h-7 w-7 text-[var(--nm-text-muted)]" />
          <p className="text-xs font-medium text-[var(--nm-text)]">No matching worker nodes</p>
          <p className="mt-1 text-[11px] text-[var(--nm-text-secondary)]">
            Adjust filters or launch workers with <code className="font-mono text-[var(--nm-blue)]">start.bat</code>.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--nm-border)] text-[11px] font-medium text-[var(--nm-text-secondary)]">
                <th className="w-7 pb-2.5" />
                {columns.map((col) => (
                  <th key={col.key} className="pb-2.5 pr-3">
                    <button
                      type="button"
                      onClick={() => toggleSort(col.key)}
                      className="inline-flex items-center gap-1 hover:text-[var(--nm-text)]"
                    >
                      {col.label}
                      <ArrowUpDown className="h-3 w-3 opacity-50" />
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--nm-border)]">
              {filtered.map((w) => {
                const online = w.status === 'online'
                const expanded = expandedId === w.worker_id
                return (
                  <React.Fragment key={w.worker_id}>
                    <tr
                      onClick={() => setExpandedId(expanded ? null : w.worker_id)}
                      className="cursor-pointer transition hover:bg-[var(--nm-surface-muted)]/50"
                    >
                      <td className="py-3 pr-1 text-[var(--nm-text-muted)]">
                        {expanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                      </td>
                      <td className="py-3 pr-3">
                        <div className="font-medium text-[var(--nm-text)]">{w.worker_id}</div>
                        <div className="text-[11px] text-[var(--nm-text-secondary)]">
                          {w.hostname} · {w.logical_cores} cores
                        </div>
                      </td>
                      <td className="py-3 pr-3">
                        <span
                          className={`nm-badge ${
                            online
                              ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'
                              : 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300'
                          }`}
                        >
                          <span className={`h-1.5 w-1.5 rounded-full ${online ? 'bg-emerald-500' : 'bg-rose-500'}`} />
                          {online ? (w.active_tasks > 0 ? 'busy' : 'online') : 'offline'}
                        </span>
                      </td>
                      <td className="py-3 pr-3 text-[11px] text-[var(--nm-text-secondary)]">
                        {w.deployment_mode === 'lan-distributed' ? 'LAN Node' : 'Local Process'}
                      </td>
                      <td className="py-3 pr-3">
                        <UsageBar value={online ? w.cpu_percent : 0} color="#2563EB" />
                      </td>
                      <td className="py-3 pr-3">
                        <UsageBar value={online ? w.ram_percent : 0} color="#7C3AED" />
                      </td>
                      <td className="py-3 pr-3 tabular-nums font-medium text-[var(--nm-blue)]">
                        {online ? w.resource_score.toFixed(1) : '—'}
                      </td>
                      <td className="py-3 pr-3 tabular-nums font-medium text-[var(--nm-text)]">
                        {w.completed_tasks}
                      </td>
                      <td className="py-3 pr-3 tabular-nums text-[var(--nm-text-secondary)]">
                        {w.completed_tasks > 0 ? `${w.avg_latency_ms.toFixed(1)} ms` : '—'}
                      </td>
                      <td className="py-3 tabular-nums text-[11px] text-[var(--nm-text-secondary)]">
                        {online ? fmtHeartbeat(w.last_heartbeat) : 'offline'}
                      </td>
                    </tr>

                    {expanded && (
                      <tr className="bg-[var(--nm-surface-muted)]/40">
                        <td colSpan={10} className="px-6 py-3.5">
                          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                            <div className="rounded-lg border border-[var(--nm-border)] bg-[var(--nm-surface)] p-3">
                              <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-[var(--nm-text-secondary)]">
                                Host-Level Metrics (Shared Hardware)
                              </div>
                              <div className="grid grid-cols-2 gap-y-1 text-xs">
                                <span className="text-[var(--nm-text-secondary)]">Hostname / IP</span>
                                <span className="font-mono text-[var(--nm-text)]">{w.hostname} ({w.ip_address})</span>
                                <span className="text-[var(--nm-text-secondary)]">Platform</span>
                                <span className="text-[var(--nm-text)]">{w.platform}</span>
                                <span className="text-[var(--nm-text-secondary)]">Logical Cores</span>
                                <span className="tabular-nums text-[var(--nm-text)]">{w.logical_cores}</span>
                                <span className="text-[var(--nm-text-secondary)]">Total / Free RAM</span>
                                <span className="tabular-nums text-[var(--nm-text)]">
                                  {w.total_ram_gb.toFixed(2)} GB / {w.ram_available_gb.toFixed(2)} GB free
                                </span>
                                <span className="text-[var(--nm-text-secondary)]">Host CPU / RAM %</span>
                                <span className="tabular-nums text-[var(--nm-text)]">
                                  {w.cpu_percent.toFixed(1)}% / {w.ram_percent.toFixed(1)}%
                                </span>
                              </div>
                            </div>

                            <div className="rounded-lg border border-[var(--nm-border)] bg-[var(--nm-surface)] p-3">
                              <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-[var(--nm-text-secondary)]">
                                Individual Worker Process Metrics
                              </div>
                              <div className="grid grid-cols-2 gap-y-1 text-xs">
                                <span className="text-[var(--nm-text-secondary)]">OS Process ID</span>
                                <span className="font-mono text-[var(--nm-text)]">
                                  {w.process_pid != null ? w.process_pid : 'Not reported yet'}
                                </span>
                                <span className="text-[var(--nm-text-secondary)]">Process CPU %</span>
                                <span className="tabular-nums text-[var(--nm-text)]">
                                  {w.process_cpu_percent != null ? `${w.process_cpu_percent.toFixed(1)}%` : 'Not reported yet'}
                                </span>
                                <span className="text-[var(--nm-text-secondary)]">Process RSS Memory</span>
                                <span className="tabular-nums text-[var(--nm-text)]">
                                  {w.process_ram_mb != null ? `${w.process_ram_mb.toFixed(1)} MB` : 'Not reported yet'}
                                </span>
                                <span className="text-[var(--nm-text-secondary)]">Active / Max Tasks</span>
                                <span className="tabular-nums text-[var(--nm-text)]">{w.active_tasks} / {w.max_concurrency}</span>
                                <span className="text-[var(--nm-text-secondary)]">Failed Tasks</span>
                                <span className="tabular-nums text-[var(--nm-text)]">{w.failed_tasks}</span>
                              </div>
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
