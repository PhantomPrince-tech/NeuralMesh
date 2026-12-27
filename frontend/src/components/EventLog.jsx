import React, { useState } from 'react'
import { Terminal } from 'lucide-react'

const LEVEL_STYLES = {
  error: 'text-rose-400',
  warning: 'text-amber-300',
  info: 'text-mesh-cyan',
}

function formatTime(ts) {
  try {
    return new Date(ts * 1000).toLocaleTimeString([], { hour12: false })
  } catch {
    return '--:--:--'
  }
}

export default function EventLog({ events }) {
  const [filter, setFilter] = useState('all')
  const categories = ['all', 'worker', 'job', 'fault_tolerance', 'scheduler', 'dedup', 'benchmark']

  const filtered = filter === 'all' ? events : events.filter((e) => e.category === filter)

  return (
    <div className="panel flex h-full flex-col p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Terminal className="h-4 w-4 text-mesh-purple" />
          <h2 className="text-sm font-semibold text-white">Live System Event Log</h2>
        </div>
        <select
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          className="rounded border border-slate-800 bg-navy-950 px-2 py-1 text-[11px] text-slate-300 outline-none focus:border-mesh-cyan"
        >
          {categories.map((cat) => (
            <option key={cat} value={cat}>
              {cat === 'all' ? 'All Events' : cat.replace('_', ' ')}
            </option>
          ))}
        </select>
      </div>

      {filtered.length === 0 ? (
        <div className="flex flex-1 items-center justify-center rounded-lg border border-dashed border-slate-800 py-8 text-xs text-slate-500">
          No events recorded for this filter.
        </div>
      ) : (
        <div className="max-h-72 space-y-1.5 overflow-y-auto rounded-lg border border-slate-800/70 bg-navy-950/70 p-2.5 font-mono text-[11px]">
          {filtered.map((ev) => (
            <div key={ev.id} className="flex gap-2 leading-relaxed">
              <span className="shrink-0 text-slate-500">{formatTime(ev.timestamp)}</span>
              <span className={`shrink-0 uppercase ${LEVEL_STYLES[ev.level] || 'text-slate-300'}`}>
                [{ev.category}]
              </span>
              <span className="text-slate-200">{ev.message}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
