import React from 'react'
import { CheckCircle2, Download, Layers, Loader2 } from 'lucide-react'
import { getExportUrl } from '../api'

const STATUS_BADGE = {
  completed: 'bg-emerald-500/15 text-emerald-300',
  completed_with_errors: 'bg-amber-500/15 text-amber-300',
  failed: 'bg-rose-500/15 text-rose-300',
  running: 'bg-cyan-500/15 text-mesh-cyan',
  pending: 'bg-slate-700/60 text-slate-300',
}

export default function JobsProgress({ jobs, selectedJobId, onSelectJob }) {
  return (
    <div className="panel p-4">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-mesh-purple" />
          <h2 className="text-sm font-semibold text-white">Batch Jobs & Real-Time Progress</h2>
        </div>
        <span className="font-mono text-[11px] text-slate-400">{jobs.length} recent</span>
      </div>

      {jobs.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-800 py-8 text-center text-xs text-slate-500">
          No inference jobs submitted yet. Submit custom text, upload a CSV, or run the 120-entry sample dataset.
        </div>
      ) : (
        <div className="max-h-80 space-y-2.5 overflow-y-auto pr-1">
          {jobs.map((job) => {
            const pct = Math.round(
              ((job.completed_tasks + job.failed_tasks) / Math.max(1, job.total_tasks)) * 100,
            )
            const isSelected = selectedJobId === job.job_id
            const distEntries = Object.entries(job.worker_distribution || {})
            return (
              <div
                key={job.job_id}
                onClick={() => onSelectJob?.(job.job_id)}
                className={`cursor-pointer rounded-lg border p-3 transition ${
                  isSelected
                    ? 'border-mesh-cyan/60 bg-navy-800/80'
                    : 'border-slate-800 bg-navy-950/60 hover:border-slate-700'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-xs font-semibold text-white">{job.name}</span>
                      <span className={`badge ${STATUS_BADGE[job.status] || STATUS_BADGE.pending}`}>
                        {job.status === 'running' && <Loader2 className="h-2.5 w-2.5 animate-spin" />}
                        {job.status === 'completed' && <CheckCircle2 className="h-2.5 w-2.5" />}
                        {job.status.replace(/_/g, ' ')}
                      </span>
                    </div>
                    <div className="mt-0.5 font-mono text-[10px] text-slate-500">
                      {job.job_id} · {job.algorithm}
                      {job.elapsed_seconds != null && ` · ${job.elapsed_seconds}s`}
                      {job.throughput_tps != null && ` · ${job.throughput_tps} tasks/s`}
                      {job.avg_latency_ms != null && ` · ${job.avg_latency_ms} ms avg`}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-slate-200">
                      {job.completed_tasks}/{job.total_tasks}
                    </span>
                    <a
                      href={getExportUrl(job.job_id)}
                      onClick={(e) => e.stopPropagation()}
                      className="inline-flex items-center gap-1 rounded border border-slate-700 bg-navy-800 px-2 py-1 text-[10px] font-medium text-mesh-cyan hover:border-mesh-cyan"
                      title="Download results as CSV"
                    >
                      <Download className="h-3 w-3" />
                      CSV
                    </a>
                  </div>
                </div>

                {/* Progress Bar */}
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${
                      job.failed_tasks > 0 && job.completed_tasks === 0
                        ? 'bg-rose-500'
                        : job.status === 'completed'
                          ? 'bg-emerald-400'
                          : 'bg-gradient-to-r from-mesh-purple to-mesh-cyan'
                    }`}
                    style={{ width: `${pct}%` }}
                  />
                </div>

                <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-400">
                  <span>
                    pending: <b className="font-mono text-slate-300">{job.pending_tasks}</b> ·
                    running: <b className="font-mono text-mesh-cyan">{job.running_tasks}</b> ·
                    retrying: <b className="font-mono text-amber-300">{job.retrying_tasks}</b> ·
                    failed: <b className="font-mono text-rose-400">{job.failed_tasks}</b>
                  </span>
                  {distEntries.length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {distEntries.map(([wid, cnt]) => (
                        <span
                          key={wid}
                          className="rounded bg-navy-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300"
                        >
                          {wid}: {cnt}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
