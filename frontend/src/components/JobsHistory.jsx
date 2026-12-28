import React from 'react'
import { CheckCircle2, ChevronDown, ChevronRight, Download, Layers, Loader2 } from 'lucide-react'
import { getExportUrl } from '../api'

const STATUS_STYLE = {
  completed: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300',
  completed_with_errors: 'bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300',
  failed: 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300',
  running: 'bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300',
  pending: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
}

export default function JobsHistory({
  jobs,
  selectedJobId,
  onSelectJob,
  selectedJobTasks,
  maxItems,
}) {
  const list = maxItems ? (jobs || []).slice(0, maxItems) : jobs || []

  return (
    <div className="nm-card flex h-full flex-col p-5">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[var(--nm-text)]">
            {maxItems ? 'Recent Jobs' : 'Job Execution & History'}
          </h3>
          <p className="text-[11px] text-[var(--nm-text-secondary)]">
            Click a job to expand real inference results and export CSV
          </p>
        </div>
        <span className="tabular-nums text-[11px] text-[var(--nm-text-secondary)]">{(jobs || []).length} total</span>
      </div>

      {list.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/40 py-10 text-center">
          <Layers className="mb-2 h-7 w-7 text-[var(--nm-text-muted)]" />
          <p className="text-xs font-medium text-[var(--nm-text)]">No jobs submitted yet</p>
          <p className="mt-1 text-[11px] text-[var(--nm-text-secondary)]">
            Submit custom text, upload a CSV, or run the 120-entry sample dataset.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5 overflow-y-auto pr-0.5">
          {list.map((job) => {
            const pct = Math.round(((job.completed_tasks + job.failed_tasks) / Math.max(1, job.total_tasks)) * 100)
            const expanded = selectedJobId === job.job_id
            const distEntries = Object.entries(job.worker_distribution || {})
            return (
              <div
                key={job.job_id}
                className={`rounded-xl border transition ${
                  expanded
                    ? 'border-blue-400/70 bg-[var(--nm-surface)]'
                    : 'border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/30 hover:border-slate-300 dark:hover:border-slate-700'
                }`}
              >
                <div
                  onClick={() => onSelectJob?.(expanded ? null : job.job_id)}
                  className="cursor-pointer p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex min-w-0 items-center gap-2">
                      {expanded ? (
                        <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[var(--nm-text-muted)]" />
                      ) : (
                        <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[var(--nm-text-muted)]" />
                      )}
                      <span className="truncate text-xs font-semibold text-[var(--nm-text)]">{job.name}</span>
                      <span className={`nm-badge ${STATUS_STYLE[job.status] || STATUS_STYLE.pending}`}>
                        {job.status === 'running' && <Loader2 className="h-2.5 w-2.5 animate-spin" />}
                        {job.status === 'completed' && <CheckCircle2 className="h-2.5 w-2.5" />}
                        {job.status.replace(/_/g, ' ')}
                      </span>
                    </div>

                    <div className="flex items-center gap-2">
                      <span className="tabular-nums text-xs font-semibold text-[var(--nm-text)]">
                        {job.completed_tasks}/{job.total_tasks} ({pct}%)
                      </span>
                      <a
                        href={getExportUrl(job.job_id)}
                        onClick={(e) => e.stopPropagation()}
                        className="nm-btn-secondary !px-2 !py-1 text-[11px] !text-[var(--nm-blue)]"
                        title="Export results as CSV"
                      >
                        <Download className="h-3 w-3" />
                        CSV
                      </a>
                    </div>
                  </div>

                  {/* Progress bar */}
                  <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-[var(--nm-surface-muted)]">
                    <div
                      className={`h-full rounded-full transition-all duration-300 ${
                        job.failed_tasks > 0 && job.completed_tasks === 0
                          ? 'bg-rose-500'
                          : job.status === 'completed'
                            ? 'bg-emerald-500'
                            : 'bg-blue-600'
                      }`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>

                  {/* Metadata strip */}
                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--nm-text-secondary)]">
                    <div className="flex flex-wrap gap-x-3 gap-y-0.5 tabular-nums">
                      <span className="font-mono text-[10px]">{job.job_id}</span>
                      <span>Scheduler: <b className="text-[var(--nm-text)]">{job.algorithm}</b></span>
                      {job.elapsed_seconds != null && <span>Duration: <b className="text-[var(--nm-text)]">{job.elapsed_seconds}s</b></span>}
                      {job.throughput_tps != null && <span>Rate: <b className="text-[var(--nm-text)]">{job.throughput_tps} tasks/s</b></span>}
                      {job.retry_count > 0 && <span className="text-amber-600 dark:text-amber-400">Retries: <b>{job.retry_count}</b></span>}
                      {job.failed_tasks > 0 && <span className="text-rose-600 dark:text-rose-400">Failed: <b>{job.failed_tasks}</b></span>}
                    </div>
                    {distEntries.length > 0 && (
                      <div className="flex flex-wrap gap-1">
                        {distEntries.map(([wid, cnt]) => (
                          <span
                            key={wid}
                            className="rounded-md border border-[var(--nm-border)] bg-[var(--nm-surface)] px-1.5 py-0.5 tabular-nums text-[10px] font-medium text-[var(--nm-text-secondary)]"
                          >
                            {wid}: {cnt}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>

                {/* Expandable Inference Results */}
                {expanded && (
                  <div className="border-t border-[var(--nm-border)] p-3.5">
                    {!selectedJobTasks ? (
                      <div className="py-4 text-center text-xs text-[var(--nm-text-secondary)]">
                        Loading inference results…
                      </div>
                    ) : selectedJobTasks.length === 0 ? (
                      <div className="py-4 text-center text-xs text-[var(--nm-text-secondary)]">
                        No task rows available.
                      </div>
                    ) : (
                      <div className="max-h-72 overflow-auto rounded-lg border border-[var(--nm-border)]">
                        <table className="w-full text-left text-xs">
                          <thead className="sticky top-0 bg-[var(--nm-surface-muted)] text-[10px] font-semibold uppercase tracking-wider text-[var(--nm-text-secondary)]">
                            <tr>
                              <th className="px-3 py-2">Text Sample</th>
                              <th className="px-3 py-2">Sentiment</th>
                              <th className="px-3 py-2">Confidence</th>
                              <th className="px-3 py-2">Worker</th>
                              <th className="px-3 py-2 text-right">Latency</th>
                              <th className="px-3 py-2 text-right">Try</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[var(--nm-border)] bg-[var(--nm-surface)]">
                            {selectedJobTasks.slice(0, 100).map((t) => {
                              const pos = t.label === 'POSITIVE'
                              const conf = t.confidence != null ? t.confidence * 100 : null
                              return (
                                <tr key={t.task_id}>
                                  <td className="max-w-sm px-3 py-2 text-[var(--nm-text)]">
                                    <div className="line-clamp-2">{t.text}</div>
                                    {t.error && <div className="text-[10px] text-rose-500">{t.error}</div>}
                                  </td>
                                  <td className="whitespace-nowrap px-3 py-2">
                                    {t.label ? (
                                      <span
                                        className={`nm-badge ${
                                          pos
                                            ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'
                                            : 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300'
                                        }`}
                                      >
                                        {t.label}
                                      </span>
                                    ) : (
                                      <span className="text-[var(--nm-text-muted)]">{t.state}</span>
                                    )}
                                  </td>
                                  <td className="whitespace-nowrap px-3 py-2">
                                    {conf != null ? (
                                      <div className="flex items-center gap-2">
                                        <div className="h-1.5 w-14 overflow-hidden rounded-full bg-[var(--nm-surface-muted)]">
                                          <div
                                            className={`h-full rounded-full ${pos ? 'bg-emerald-500' : 'bg-rose-500'}`}
                                            style={{ width: `${Math.min(100, conf)}%` }}
                                          />
                                        </div>
                                        <span className="tabular-nums text-[11px]">{conf.toFixed(1)}%</span>
                                      </div>
                                    ) : (
                                      '—'
                                    )}
                                  </td>
                                  <td className="whitespace-nowrap px-3 py-2 font-mono text-[11px] text-[var(--nm-text-secondary)]">
                                    {t.worker_id || '—'}
                                  </td>
                                  <td className="whitespace-nowrap px-3 py-2 text-right tabular-nums text-[11px] text-[var(--nm-text-secondary)]">
                                    {t.execution_time_ms != null ? `${t.execution_time_ms.toFixed(1)} ms` : '—'}
                                  </td>
                                  <td className="whitespace-nowrap px-3 py-2 text-right tabular-nums text-[11px] text-[var(--nm-text-secondary)]">
                                    {t.attempts}
                                  </td>
                                </tr>
                              )
                            })}
                          </tbody>
                        </table>
                        {selectedJobTasks.length > 100 && (
                          <div className="border-t border-[var(--nm-border)] bg-[var(--nm-surface-muted)] px-3 py-1.5 text-center text-[11px] text-[var(--nm-text-secondary)]">
                            Showing first 100 of {selectedJobTasks.length} rows. Download CSV for full dataset.
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
