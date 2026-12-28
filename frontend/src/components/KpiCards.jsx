import React from 'react'
import { AlertCircle, CheckCircle2, Clock, Cpu, HardDrive, Server } from 'lucide-react'

function Sparkline({ values, color }) {
  const valid = (values || []).filter((v) => v != null && Number.isFinite(v))
  if (valid.length < 2) {
    return (
      <div className="flex h-7 items-center text-[10px] text-[var(--nm-text-muted)]">
        Collecting samples…
      </div>
    )
  }
  const w = 112
  const h = 28
  const min = Math.min(...valid)
  const max = Math.max(...valid)
  const span = max - min || 1
  const pts = valid.map((v, i) => {
    const x = (i / (valid.length - 1)) * w
    const y = h - 3 - ((v - min) / span) * (h - 6)
    return `${x.toFixed(1)},${y.toFixed(1)}`
  })
  const area = `0,${h} ${pts.join(' ')} ${w},${h}`

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-7 w-full overflow-visible" preserveAspectRatio="none">
      <polygon points={area} fill={color} fillOpacity="0.10" />
      <polyline points={pts.join(' ')} fill="none" stroke={color} strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function calcDelta(values) {
  const valid = (values || []).filter((v) => v != null && Number.isFinite(v))
  if (valid.length < 10) return null
  const first = valid[0]
  const last = valid[valid.length - 1]
  if (first === 0) return null
  const pct = ((last - first) / Math.abs(first)) * 100
  if (!Number.isFinite(pct) || Math.abs(pct) < 0.1) return null
  return pct
}

function KpiCard({ icon: Icon, iconColor, label, value, sub, sparkValues, sparkColor, showDelta = false }) {
  const delta = showDelta ? calcDelta(sparkValues) : null
  return (
    <div className="nm-card flex flex-col justify-between p-4 transition hover:border-slate-300 dark:hover:border-slate-700">
      <div className="flex items-start justify-between gap-2">
        <div className="text-xs font-medium text-[var(--nm-text-secondary)]">{label}</div>
        <div
          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg"
          style={{ backgroundColor: `${iconColor}14`, color: iconColor }}
        >
          <Icon className="h-3.5 w-3.5" />
        </div>
      </div>

      <div className="mt-2 flex items-baseline gap-2">
        <div className="tabular-nums text-2xl font-semibold tracking-tight text-[var(--nm-text)]">{value}</div>
        {delta !== null && (
          <span
            className={`tabular-nums text-[11px] font-medium ${
              delta >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
            }`}
          >
            {delta > 0 ? '+' : ''}
            {delta.toFixed(1)}%
          </span>
        )}
      </div>

      <div className="mt-0.5 truncate text-[11px] text-[var(--nm-text-secondary)]">{sub}</div>

      <div className="mt-2.5">
        <Sparkline values={sparkValues} color={sparkColor} />
      </div>
    </div>
  )
}

export default function KpiCards({ summary, history }) {
  const tasks = summary?.tasks || {}
  const activeCount = (tasks.pending || 0) + (tasks.retrying || 0) + (tasks.running || 0)
  const tail = (history || []).slice(-30)

  const uniqueHosts = summary?.unique_hosts ?? 0
  const hostText = uniqueHosts === 1 ? '1 host' : `${uniqueHosts} hosts`
  const coresText = `${summary?.total_cores ?? 0} logical cores · ${hostText}`

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
      <KpiCard
        icon={Server}
        iconColor="#2563EB"
        label="Active Workers"
        value={`${summary?.online_workers ?? 0}/${summary?.total_workers ?? 0}`}
        sub={coresText}
        sparkValues={tail.map((p) => p.online_workers)}
        sparkColor="#2563EB"
      />
      <KpiCard
        icon={Cpu}
        iconColor="#2563EB"
        label="CPU Utilization"
        value={`${(summary?.avg_cpu_percent ?? 0).toFixed(1)}%`}
        sub={summary?.shared_host ? 'Deduplicated host CPU' : 'Host-weighted via psutil'}
        sparkValues={tail.map((p) => p.cpu_percent)}
        sparkColor="#2563EB"
        showDelta
      />
      <KpiCard
        icon={HardDrive}
        iconColor="#7C3AED"
        label="Memory Usage"
        value={`${(summary?.avg_ram_percent ?? 0).toFixed(1)}%`}
        sub={
          summary?.total_ram_gb
            ? `${(summary.ram_available_gb ?? 0).toFixed(2)} / ${summary.total_ram_gb.toFixed(2)} GB free`
            : 'Host-weighted via psutil'
        }
        sparkValues={tail.map((p) => p.ram_percent)}
        sparkColor="#7C3AED"
        showDelta
      />
      <KpiCard
        icon={CheckCircle2}
        iconColor="#10B981"
        label="Completed Tasks"
        value={(tasks.completed ?? 0).toLocaleString()}
        sub={`${(tasks.total ?? 0).toLocaleString()} total recorded`}
        sparkValues={tail.map((p) => p.completed_total)}
        sparkColor="#10B981"
      />
      <KpiCard
        icon={Clock}
        iconColor="#F59E0B"
        label="Queued & Running"
        value={activeCount.toLocaleString()}
        sub={`${tasks.running ?? 0} running · ${tasks.pending ?? 0} queued${tasks.retrying ? ` · ${tasks.retrying} retry` : ''}`}
        sparkValues={tail.map((p) => p.running_tasks + p.pending_tasks + p.retrying_tasks)}
        sparkColor="#F59E0B"
      />
      <KpiCard
        icon={AlertCircle}
        iconColor="#EF4444"
        label="Failed Tasks"
        value={(tasks.failed ?? 0).toLocaleString()}
        sub={(tasks.failed ?? 0) === 0 ? 'Zero failures recorded' : 'After max retry limit'}
        sparkValues={tail.map((p) => p.failed_tasks)}
        sparkColor="#EF4444"
      />
    </div>
  )
}
