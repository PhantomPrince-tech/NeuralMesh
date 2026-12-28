import React, { useEffect, useMemo, useRef, useState } from 'react'
import { BarChart3, Loader2, Play } from 'lucide-react'
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  Legend,
  LinearScale,
  Tooltip,
} from 'chart.js'
import { runBenchmark } from '../api'

Chart.register(BarController, BarElement, CategoryScale, Legend, LinearScale, Tooltip)

const CONFIG_COLORS = {
  '1 Worker (Baseline)': '#64748B',
  '3 Workers — Round Robin': '#2563EB',
  '3 Workers — Resource Aware': '#7C3AED',
}

export default function BenchmarkPanel({ benchmarks, onlineWorkers, dark, onError }) {
  const [running, setRunning] = useState(false)
  const [datasetSize, setDatasetSize] = useState(30)
  const [trials, setTrials] = useState(1)
  const tpCanvasRef = useRef(null)
  const spCanvasRef = useRef(null)
  const tpChartRef = useRef(null)
  const spChartRef = useRef(null)

  const latest = benchmarks?.[0] || null
  const results = useMemo(() => latest?.results || [], [latest])
  const uniqueSizes = useMemo(
    () => Array.from(new Set(results.map((r) => Number(r.dataset_size || 0)).filter(Boolean))).sort((a, b) => a - b),
    [results],
  )
  const isMultiSize = uniqueSizes.length > 1

  const configNames = useMemo(() => {
    const names = Array.from(new Set(results.map((r) => r.config || r.label)))
    return names
  }, [results])

  // Honest comparison note for largest dataset size
  const summaryNote = useMemo(() => {
    if (!results.length) return null
    const maxN = uniqueSizes.length ? uniqueSizes[uniqueSizes.length - 1] : null
    const slice = maxN ? results.filter((r) => Number(r.dataset_size) === maxN) : results
    const rr = slice.find((r) => r.algorithm === 'round_robin' && (r.workers || 1) >= 3) || slice.find((r) => r.algorithm === 'round_robin')
    const ra = slice.find((r) => r.algorithm === 'resource_aware')
    if (rr && ra && Number(rr.throughput_tps) > 0) {
      const pct = ((Number(ra.throughput_tps) - Number(rr.throughput_tps)) / Number(rr.throughput_tps)) * 100
      return {
        label: maxN ? `RA vs RR at n=${maxN}` : 'RA vs RR',
        pct,
      }
    }
    return null
  }, [results, uniqueSizes])

  useEffect(() => {
    if (!tpCanvasRef.current || results.length === 0) return
    if (tpChartRef.current) tpChartRef.current.destroy()
    const textColor = dark ? '#cbd5e1' : '#475569'
    const gridColor = dark ? 'rgba(148,163,184,0.14)' : 'rgba(15,23,42,0.08)'

    const labels = isMultiSize ? uniqueSizes.map((s) => `${s} tasks`) : results.map((r) => r.label)
    const datasets = isMultiSize
      ? configNames.map((cfg) => ({
          label: cfg,
          data: uniqueSizes.map((s) => {
            const match = results.find((r) => (r.config || r.label) === cfg && Number(r.dataset_size) === s)
            return match ? Number(match.throughput_tps || 0) : 0
          }),
          backgroundColor: CONFIG_COLORS[cfg] || '#2563EB',
          borderRadius: 6,
          maxBarThickness: 38,
        }))
      : [
          {
            label: 'Throughput (tasks/s)',
            data: results.map((r) => Number(r.throughput_tps || 0)),
            backgroundColor: '#2563EB',
            borderRadius: 6,
            maxBarThickness: 44,
          },
        ]

    tpChartRef.current = new Chart(tpCanvasRef.current, {
      type: 'bar',
      data: { labels, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        plugins: {
          legend: {
            position: 'top',
            align: 'end',
            labels: { color: textColor, boxWidth: 10, boxHeight: 10, usePointStyle: true, font: { size: 11 } },
          },
          tooltip: {
            backgroundColor: '#0f172a',
            padding: 10,
            cornerRadius: 8,
            callbacks: {
              label: (ctx) => `${ctx.dataset.label}: ${Number(ctx.parsed.y).toFixed(2)} tasks/s`,
            },
          },
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: textColor, maxRotation: 0, font: { size: 11 } } },
          y: {
            beginAtZero: true,
            grid: { color: gridColor },
            ticks: { color: textColor, maxTicksLimit: 6, font: { size: 10 }, callback: (v) => `${v}/s` },
          },
        },
      },
    })

    return () => {
      if (tpChartRef.current) {
        tpChartRef.current.destroy()
        tpChartRef.current = null
      }
    }
  }, [results, isMultiSize, uniqueSizes, configNames, dark])

  useEffect(() => {
    if (!spCanvasRef.current || results.length === 0) return
    if (spChartRef.current) spChartRef.current.destroy()
    const textColor = dark ? '#cbd5e1' : '#475569'
    const gridColor = dark ? 'rgba(148,163,184,0.14)' : 'rgba(15,23,42,0.08)'

    const labels = isMultiSize ? uniqueSizes.map((s) => `${s} tasks`) : results.map((r) => r.label)
    const datasets = isMultiSize
      ? configNames.map((cfg) => ({
          label: cfg,
          data: uniqueSizes.map((s) => {
            const match = results.find((r) => (r.config || r.label) === cfg && Number(r.dataset_size) === s)
            return match ? Number(match.speedup_ratio || 1) : 0
          }),
          backgroundColor: CONFIG_COLORS[cfg] || '#7C3AED',
          borderRadius: 6,
          maxBarThickness: 38,
        }))
      : [
          {
            label: 'Avg Latency (ms)',
            data: results.map((r) => Number(r.avg_latency_ms || 0)),
            backgroundColor: '#7C3AED',
            borderRadius: 6,
            maxBarThickness: 44,
          },
        ]

    spChartRef.current = new Chart(spCanvasRef.current, {
      type: 'bar',
      data: { labels, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        plugins: {
          legend: {
            position: 'top',
            align: 'end',
            labels: { color: textColor, boxWidth: 10, boxHeight: 10, usePointStyle: true, font: { size: 11 } },
          },
          tooltip: {
            backgroundColor: '#0f172a',
            padding: 10,
            cornerRadius: 8,
            callbacks: {
              label: (ctx) =>
                isMultiSize
                  ? `${ctx.dataset.label}: ${Number(ctx.parsed.y).toFixed(2)}x`
                  : `${ctx.dataset.label}: ${Number(ctx.parsed.y).toFixed(2)} ms`,
            },
          },
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: textColor, maxRotation: 0, font: { size: 11 } } },
          y: {
            beginAtZero: true,
            grid: { color: gridColor },
            ticks: {
              color: textColor,
              maxTicksLimit: 6,
              font: { size: 10 },
              callback: (v) => (isMultiSize ? `${v}x` : `${v} ms`),
            },
          },
        },
      },
    })

    return () => {
      if (spChartRef.current) {
        spChartRef.current.destroy()
        spChartRef.current = null
      }
    }
  }, [results, isMultiSize, uniqueSizes, configNames, dark])

  const handleRun = async () => {
    onError?.('')
    setRunning(true)
    try {
      await runBenchmark(Number(datasetSize) || 30, Number(trials) || 1)
    } catch (err) {
      onError?.(err.message || 'Benchmark failed.')
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="nm-card p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-[var(--nm-text)]">Scheduler Benchmark Comparison</h3>
            <p className="text-[11px] text-[var(--nm-text-secondary)]">
              Measured sequential runs with model warmup comparing single worker vs Round-Robin vs Resource-Aware
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={datasetSize}
              onChange={(e) => setDatasetSize(e.target.value)}
              disabled={running}
              className="nm-input !py-1.5"
              aria-label="Benchmark dataset size"
            >
              <option value={20}>20 texts</option>
              <option value={30}>30 texts</option>
              <option value={60}>60 texts</option>
              <option value={120}>120 texts</option>
            </select>
            <select
              value={trials}
              onChange={(e) => setTrials(e.target.value)}
              disabled={running}
              className="nm-input !py-1.5"
              aria-label="Benchmark trials"
            >
              <option value={1}>1 trial</option>
              <option value={2}>2 trials</option>
              <option value={3}>3 trials</option>
            </select>
            <button
              type="button"
              disabled={running || onlineWorkers === 0}
              onClick={handleRun}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:opacity-50"
            >
              {running ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
              {running ? 'Running…' : 'Run Live Benchmark'}
            </button>
          </div>
        </div>

        {!latest ? (
          <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/40 py-12 text-center">
            <BarChart3 className="mb-2 h-8 w-8 text-[var(--nm-text-muted)]" />
            <p className="text-xs font-medium text-[var(--nm-text)]">No benchmark runs recorded yet</p>
            <p className="mt-1 max-w-md text-[11px] text-[var(--nm-text-secondary)]">
              Click <b>Run Live Benchmark</b> or execute <code className="font-mono">python benchmarks/comprehensive_benchmark.py</code>.
            </p>
          </div>
        ) : (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/60 px-3.5 py-2.5 text-xs text-[var(--nm-text-secondary)]">
              <span>
                <b className="text-[var(--nm-text)]">Methodology:</b>{' '}
                {latest.environment?.note || 'Sequential warmed-up comparison on identical dataset.'}
              </span>
              {summaryNote && (
                <span
                  className={`nm-badge font-semibold ${
                    summaryNote.pct >= 0
                      ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'
                      : 'bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300'
                  }`}
                >
                  {summaryNote.label}: {summaryNote.pct >= 0 ? '+' : ''}
                  {summaryNote.pct.toFixed(1)}% throughput
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <div className="min-w-0 overflow-hidden rounded-xl border border-[var(--nm-border)] bg-[var(--nm-surface)] p-4">
                <div className="mb-2 text-xs font-semibold text-[var(--nm-text)]">
                  Throughput Comparison (tasks/sec)
                </div>
                <div className="relative h-[240px] w-full overflow-hidden">
                  <canvas ref={tpCanvasRef} />
                </div>
              </div>
              <div className="min-w-0 overflow-hidden rounded-xl border border-[var(--nm-border)] bg-[var(--nm-surface)] p-4">
                <div className="mb-2 text-xs font-semibold text-[var(--nm-text)]">
                  {isMultiSize ? 'Speedup Relative to Single Worker (x)' : 'Average Latency (ms)'}
                </div>
                <div className="relative h-[240px] w-full overflow-hidden">
                  <canvas ref={spCanvasRef} />
                </div>
              </div>
            </div>

            <div className="overflow-x-auto rounded-xl border border-[var(--nm-border)]">
              <table className="w-full min-w-[920px] text-left text-xs">
                <thead className="bg-[var(--nm-surface-muted)] text-[10px] font-semibold uppercase tracking-wider text-[var(--nm-text-secondary)]">
                  <tr>
                    <th className="px-3.5 py-2.5">Configuration</th>
                    <th className="px-3 py-2.5 text-right">Size</th>
                    <th className="px-3 py-2.5 text-right">Time (s)</th>
                    <th className="px-3 py-2.5 text-right">Throughput</th>
                    <th className="px-3 py-2.5 text-right">Avg (ms)</th>
                    <th className="px-3 py-2.5 text-right">P95 (ms)</th>
                    <th className="px-3 py-2.5 text-right">CPU %</th>
                    <th className="px-3 py-2.5 text-right">Peak RAM</th>
                    <th className="px-3 py-2.5 text-right">Failed</th>
                    <th className="px-3 py-2.5 text-right">Speedup</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--nm-border)] tabular-nums">
                  {results.map((r) => {
                    const sp = Number(r.speedup_ratio || 1)
                    return (
                      <tr key={`${r.label}-${r.dataset_size}-${r.algorithm}`} className="hover:bg-[var(--nm-surface-muted)]/40">
                        <td className="px-3.5 py-2.5 font-medium text-[var(--nm-text)]">
                          {r.config || r.label}
                        </td>
                        <td className="px-3 py-2.5 text-right">{r.dataset_size}</td>
                        <td className="px-3 py-2.5 text-right">
                          {Number(r.total_time_s).toFixed(3)}
                          {r.total_time_std_s != null ? (
                            <span className="ml-1 text-[10px] text-[var(--nm-text-secondary)]">
                              ±{Number(r.total_time_std_s).toFixed(3)}
                            </span>
                          ) : null}
                        </td>
                        <td className="px-3 py-2.5 text-right font-semibold text-[var(--nm-blue)]">
                          {Number(r.throughput_tps).toFixed(2)} /s
                        </td>
                        <td className="px-3 py-2.5 text-right">{Number(r.avg_latency_ms).toFixed(2)}</td>
                        <td className="px-3 py-2.5 text-right">
                          {r.p95_latency_ms != null ? Number(r.p95_latency_ms).toFixed(2) : '—'}
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          {r.avg_cpu_percent != null ? `${Number(r.avg_cpu_percent).toFixed(1)}%` : '—'}
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          {r.peak_ram_percent != null
                            ? `${Number(r.peak_ram_percent).toFixed(1)}%${r.peak_ram_used_gb != null ? ` (${Number(r.peak_ram_used_gb).toFixed(2)}G)` : ''}`
                            : '—'}
                        </td>
                        <td className="px-3 py-2.5 text-right">{r.failed_tasks ?? 0}</td>
                        <td
                          className={`px-3 py-2.5 text-right font-semibold ${
                            sp > 1.02
                              ? 'text-emerald-600 dark:text-emerald-400'
                              : sp < 0.98
                                ? 'text-amber-600 dark:text-amber-400'
                                : 'text-[var(--nm-text-secondary)]'
                          }`}
                        >
                          {sp.toFixed(2)}x
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
