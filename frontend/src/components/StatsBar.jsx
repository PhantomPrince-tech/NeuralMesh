import React from 'react'
import { Activity, AlertTriangle, CheckCircle2, Clock, Cpu, HardDrive, Server } from 'lucide-react'

function StatCard({ icon: Icon, label, value, sub, accent = 'text-slate-100', iconBg = 'bg-slate-800/80 text-mesh-cyan' }) {
  return (
    <div className="panel flex items-center gap-3 p-3.5">
      <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${iconBg}`}>
        <Icon className="h-5 w-5" />
      </div>
      <div className="min-w-0">
        <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">{label}</div>
        <div className={`truncate font-mono text-xl font-semibold leading-tight ${accent}`}>{value}</div>
        {sub && <div className="truncate text-[11px] text-slate-500">{sub}</div>}
      </div>
    </div>
  )
}

export default function StatsBar({ summary }) {
  const tasks = summary?.tasks || {}
  const pendingTotal = (tasks.pending || 0) + (tasks.retrying || 0)

  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      <StatCard
        icon={Server}
        label="Workers Online"
        value={`${summary?.online_workers ?? 0} / ${summary?.total_workers ?? 0}`}
        sub={`${summary?.total_cores ?? 0} logical cores · ${summary?.unique_hosts ?? 0} ${summary?.unique_hosts === 1 ? 'host' : 'hosts'}`}
        accent="text-mesh-cyan"
        iconBg="bg-cyan-500/10 text-mesh-cyan"
      />
      <StatCard
        icon={Cpu}
        label="Avg CPU"
        value={`${(summary?.avg_cpu_percent ?? 0).toFixed(1)}%`}
        sub={summary?.shared_host ? 'Deduplicated host CPU' : 'Host-weighted via psutil'}
        iconBg="bg-purple-500/10 text-mesh-purple"
      />
      <StatCard
        icon={HardDrive}
        label="Avg RAM"
        value={`${(summary?.avg_ram_percent ?? 0).toFixed(1)}%`}
        sub={
          summary?.total_ram_gb
            ? `${(summary.ram_available_gb ?? 0).toFixed(1)} / ${summary.total_ram_gb.toFixed(1)} GB free`
            : 'Host-weighted via psutil'
        }
        iconBg="bg-indigo-500/10 text-indigo-400"
      />
      <StatCard
        icon={CheckCircle2}
        label="Completed"
        value={tasks.completed ?? 0}
        sub={`${tasks.total ?? 0} total tasks`}
        accent="text-emerald-400"
        iconBg="bg-emerald-500/10 text-emerald-400"
      />
      <StatCard
        icon={Clock}
        label="Queue / Active"
        value={`${pendingTotal} / ${tasks.running ?? 0}`}
        sub={tasks.retrying ? `${tasks.retrying} retrying` : 'pending / running'}
        accent="text-amber-300"
        iconBg="bg-amber-500/10 text-amber-400"
      />
      <StatCard
        icon={AlertTriangle}
        label="Failed"
        value={tasks.failed ?? 0}
        sub={tasks.failed ? 'After max retries' : 'Healthy cluster'}
        accent={tasks.failed ? 'text-rose-400' : 'text-slate-300'}
        iconBg={tasks.failed ? 'bg-rose-500/10 text-rose-400' : 'bg-slate-800/80 text-slate-400'}
      />
    </div>
  )
}
