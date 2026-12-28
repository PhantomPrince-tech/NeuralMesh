import React, { useMemo, useState } from 'react'
import { AlertCircle, AlertTriangle, Info, ScrollText, Trash2 } from 'lucide-react'

function fmtTime(ts) {
  try {
    return new Date(ts * 1000).toLocaleTimeString([], { hour12: false })
  } catch {
    return '--:--:--'
  }
}

const LEVEL_META = {
  error: { icon: AlertCircle, color: 'text-rose-500', bg: 'bg-rose-50 dark:bg-rose-500/15' },
  warning: { icon: AlertTriangle, color: 'text-amber-500', bg: 'bg-amber-50 dark:bg-amber-500/15' },
  info: { icon: Info, color: 'text-blue-600 dark:text-blue-400', bg: 'bg-blue-50 dark:bg-blue-500/15' },
}

export default function EventTimeline({ events, compact = false }) {
  const [severity, setSeverity] = useState('all')
  const [category, setCategory] = useState('all')
  const [clearedBeforeId, setClearedBeforeId] = useState(0)

  const filtered = useMemo(() => {
    return (events || []).filter((e) => {
      if (e.id <= clearedBeforeId) return false
      if (severity !== 'all' && e.level !== severity) return false
      if (category !== 'all' && e.category !== category) return false
      return true
    })
  }, [events, severity, category, clearedBeforeId])

  const maxId = (events || []).reduce((m, e) => Math.max(m, e.id || 0), 0)

  return (
    <div className="nm-card flex h-full flex-col p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[var(--nm-text)]">Live Activity Timeline</h3>
          <p className="text-[11px] text-[var(--nm-text-secondary)]">Actual coordinator events from SQLite</p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            className="nm-input !py-1 !px-2 text-[11px]"
            aria-label="Filter by severity"
          >
            <option value="all">All levels</option>
            <option value="info">Info</option>
            <option value="warning">Warning</option>
            <option value="error">Error</option>
          </select>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="nm-input !py-1 !px-2 text-[11px]"
            aria-label="Filter by category"
          >
            <option value="all">All types</option>
            <option value="worker">Worker</option>
            <option value="job">Job</option>
            <option value="fault_tolerance">Fault tolerance</option>
            <option value="scheduler">Scheduler</option>
            <option value="dedup">Dedup</option>
            <option value="benchmark">Benchmark</option>
          </select>
          <button
            type="button"
            onClick={() => setClearedBeforeId(maxId)}
            className="nm-btn-secondary !px-2 !py-1 text-[11px]"
            title="Clear current view (backend history preserved)"
          >
            <Trash2 className="h-3 w-3" />
            Clear
          </button>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/40 py-10 text-center">
          <ScrollText className="mb-2 h-7 w-7 text-[var(--nm-text-muted)]" />
          <p className="text-xs font-medium text-[var(--nm-text)]">No events in current view</p>
        </div>
      ) : (
        <div className={`${compact ? 'max-h-[340px]' : 'max-h-[560px]'} space-y-2 overflow-y-auto pr-1`}>
          {filtered.map((ev) => {
            const meta = LEVEL_META[ev.level] || LEVEL_META.info
            const Icon = meta.icon
            return (
              <div
                key={ev.id}
                className="flex items-start gap-3 rounded-lg border border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/30 px-3 py-2.5 text-xs"
              >
                <div className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md ${meta.bg} ${meta.color}`}>
                  <Icon className="h-3.5 w-3.5" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-[var(--nm-text)]">{ev.message}</div>
                  <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[10px] text-[var(--nm-text-secondary)]">
                    <span className="tabular-nums">{fmtTime(ev.timestamp)}</span>
                    <span className="uppercase font-medium">{ev.category.replace('_', ' ')}</span>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
