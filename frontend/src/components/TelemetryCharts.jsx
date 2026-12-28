import React, { useEffect, useMemo, useRef, useState } from 'react'
import {
  ArcElement,
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  DoughnutController,
  Filler,
  Legend,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  Tooltip,
} from 'chart.js'

Chart.register(
  ArcElement,
  BarController,
  BarElement,
  CategoryScale,
  DoughnutController,
  Filler,
  Legend,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  Tooltip,
)

function fmtTime(ts) {
  try {
    return new Date(ts * 1000).toLocaleTimeString([], {
      hour12: false,
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    })
  } catch {
    return ''
  }
}

function getPalette(dark) {
  return {
    text: dark ? '#cbd5e1' : '#475569',
    grid: dark ? 'rgba(148, 163, 184, 0.14)' : 'rgba(15, 23, 42, 0.08)',
    tooltipBg: '#0f172a',
    tooltipText: '#f8fafc',
    border: dark ? '#334155' : '#cbd5e1',
  }
}

export const TIME_RANGES = [
  { label: '1m', seconds: 60 },
  { label: '5m', seconds: 300 },
  { label: '15m', seconds: 900 },
  { label: '1h', seconds: 3600 },
]

export function RangeSelector({ value, onChange }) {
  return (
    <div className="inline-flex rounded-lg border border-[var(--nm-border)] bg-[var(--nm-surface-muted)] p-0.5 text-[11px]">
      {TIME_RANGES.map((r) => (
        <button
          key={r.seconds}
          type="button"
          onClick={() => onChange(r.seconds)}
          className={`rounded-md px-2 py-0.5 font-medium transition ${
            value === r.seconds
              ? 'bg-[var(--nm-surface)] text-[var(--nm-blue)] shadow-sm'
              : 'text-[var(--nm-text-secondary)] hover:text-[var(--nm-text)]'
          }`}
        >
          {r.label}
        </button>
      ))}
    </div>
  )
}

function useChartInstance(type, configFactory, dark) {
  const canvasRef = useRef(null)
  const chartRef = useRef(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    if (chartRef.current) {
      chartRef.current.destroy()
    }
    chartRef.current = new Chart(canvas, configFactory(getPalette(dark)))
    return () => {
      if (chartRef.current) {
        chartRef.current.destroy()
        chartRef.current = null
      }
    }
    // Only recreate when chart type or theme polarity changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [type, dark])

  return { canvasRef, chartRef }
}

function EmptyChart({ message }) {
  return (
    <div className="flex h-full min-h-[200px] items-center justify-center rounded-xl border border-dashed border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/50 px-4 text-center text-xs text-[var(--nm-text-secondary)]">
      {message}
    </div>
  )
}

export function CpuRamChart({ history, rangeSeconds, onRangeChange, dark }) {
  const hasData = (history || []).length >= 2
  const { canvasRef, chartRef } = useChartInstance(
    'cpu-ram',
    (p) => ({
      type: 'line',
      data: {
        labels: [],
        datasets: [
          {
            label: 'CPU %',
            data: [],
            borderColor: '#2563EB',
            backgroundColor: 'rgba(37, 99, 235, 0.08)',
            borderWidth: 2,
            pointRadius: 0,
            pointHoverRadius: 4,
            tension: 0.3,
            fill: true,
          },
          {
            label: 'RAM %',
            data: [],
            borderColor: '#7C3AED',
            backgroundColor: 'rgba(124, 58, 237, 0.06)',
            borderWidth: 2,
            pointRadius: 0,
            pointHoverRadius: 4,
            tension: 0.3,
            fill: true,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: {
            position: 'top',
            align: 'end',
            labels: { color: p.text, boxWidth: 10, boxHeight: 10, usePointStyle: true, font: { size: 11 } },
          },
          tooltip: {
            backgroundColor: p.tooltipBg,
            titleColor: p.tooltipText,
            bodyColor: p.tooltipText,
            padding: 10,
            cornerRadius: 8,
            callbacks: {
              label: (ctx) => `${ctx.dataset.label}: ${Number(ctx.parsed.y).toFixed(1)}%`,
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: p.text, autoSkip: true, maxRotation: 0, maxTicksLimit: 6, font: { size: 10 } },
          },
          y: {
            min: 0,
            max: 100,
            grid: { color: p.grid },
            ticks: { color: p.text, maxTicksLimit: 6, font: { size: 10 }, callback: (v) => `${v}%` },
          },
        },
        layout: { padding: { top: 4, right: 8, bottom: 2, left: 2 } },
      },
    }),
    dark,
  )

  useEffect(() => {
    const chart = chartRef.current
    if (!chart || !history) return
    chart.data.labels = history.map((pt) => fmtTime(pt.timestamp))
    chart.data.datasets[0].data = history.map((pt) => pt.cpu_percent)
    chart.data.datasets[1].data = history.map((pt) => pt.ram_percent)
    chart.update('none')
  }, [history, dark, chartRef])

  return (
    <div className="nm-card flex h-full min-w-0 flex-col overflow-hidden p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[var(--nm-text)]">CPU &amp; Memory Utilization</h3>
          <p className="text-[11px] text-[var(--nm-text-secondary)]">
            Deduplicated host telemetry via psutil
          </p>
        </div>
        <RangeSelector value={rangeSeconds} onChange={onRangeChange} />
      </div>
      <div className="relative h-[390px] w-full overflow-hidden">
        {!hasData ? (
          <EmptyChart message="Collecting live CPU and RAM samples. Chart updates automatically every second." />
        ) : null}
        <canvas ref={canvasRef} className={hasData ? '' : 'hidden'} />
      </div>
    </div>
  )
}

export function ThroughputChart({ history, dark }) {
  const hasData = (history || []).length >= 2
  const { canvasRef, chartRef } = useChartInstance(
    'throughput',
    (p) => ({
      type: 'line',
      data: {
        labels: [],
        datasets: [
          {
            label: 'Tasks/sec',
            data: [],
            borderColor: '#2563EB',
            backgroundColor: 'rgba(37, 99, 235, 0.14)',
            borderWidth: 2,
            pointRadius: 0,
            pointHoverRadius: 4,
            tension: 0.35,
            fill: true,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: p.tooltipBg,
            padding: 10,
            cornerRadius: 8,
            callbacks: {
              label: (ctx) => `${Number(ctx.parsed.y).toFixed(2)} tasks/s`,
            },
          },
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: p.text, autoSkip: true, maxRotation: 0, maxTicksLimit: 5, font: { size: 10 } } },
          y: {
            beginAtZero: true,
            suggestedMax: 10,
            grid: { color: p.grid },
            ticks: { color: p.text, maxTicksLimit: 5, font: { size: 10 } },
          },
        },
        layout: { padding: { top: 6, right: 8, bottom: 2, left: 2 } },
      },
    }),
    dark,
  )

  useEffect(() => {
    const chart = chartRef.current
    if (!chart || !history) return
    chart.data.labels = history.map((pt) => fmtTime(pt.timestamp))
    chart.data.datasets[0].data = history.map((pt) => pt.throughput_tps)
    chart.update('none')
  }, [history, dark, chartRef])

  return (
    <div className="nm-card flex h-full min-w-0 flex-col overflow-hidden p-5">
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-[var(--nm-text)]">System Throughput</h3>
        <p className="text-[11px] text-[var(--nm-text-secondary)]">Actual completed tasks per second</p>
      </div>
      <div className="relative h-[230px] w-full overflow-hidden">
        {!hasData && <EmptyChart message="Waiting for live throughput samples." />}
        <canvas ref={canvasRef} className={hasData ? '' : 'hidden'} />
      </div>
    </div>
  )
}

export function LatencyChart({ history, dark }) {
  const latencyPoints = useMemo(
    () => (history || []).filter((pt) => pt.avg_latency_ms != null),
    [history],
  )
  const hasData = latencyPoints.length >= 1

  const { canvasRef, chartRef } = useChartInstance(
    'latency',
    (p) => ({
      type: 'line',
      data: {
        labels: [],
        datasets: [
          {
            label: 'Avg (ms)',
            data: [],
            borderColor: '#10B981',
            backgroundColor: 'rgba(16, 185, 129, 0.08)',
            borderWidth: 2,
            pointRadius: 1.5,
            pointHoverRadius: 4,
            tension: 0.3,
            fill: false,
          },
          {
            label: 'P95 (ms)',
            data: [],
            borderColor: '#F59E0B',
            backgroundColor: 'rgba(245, 158, 11, 0.06)',
            borderWidth: 2,
            borderDash: [4, 3],
            pointRadius: 1.5,
            pointHoverRadius: 4,
            tension: 0.3,
            fill: false,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: {
            position: 'top',
            align: 'end',
            labels: { color: p.text, boxWidth: 10, boxHeight: 10, usePointStyle: true, font: { size: 11 } },
          },
          tooltip: {
            backgroundColor: p.tooltipBg,
            padding: 10,
            cornerRadius: 8,
            callbacks: {
              label: (ctx) => `${ctx.dataset.label}: ${Number(ctx.parsed.y).toFixed(2)} ms`,
            },
          },
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: p.text, autoSkip: true, maxRotation: 0, maxTicksLimit: 5, font: { size: 10 } } },
          y: {
            beginAtZero: true,
            grid: { color: p.grid },
            ticks: { color: p.text, maxTicksLimit: 5, font: { size: 10 }, callback: (v) => `${v} ms` },
          },
        },
        layout: { padding: { top: 4, right: 8, bottom: 2, left: 2 } },
      },
    }),
    dark,
  )

  useEffect(() => {
    const chart = chartRef.current
    if (!chart) return
    chart.data.labels = latencyPoints.map((pt) => fmtTime(pt.timestamp))
    chart.data.datasets[0].data = latencyPoints.map((pt) => pt.avg_latency_ms)
    chart.data.datasets[1].data = latencyPoints.map((pt) => pt.p95_latency_ms)
    chart.update('none')
  }, [latencyPoints, dark, chartRef])

  return (
    <div className="nm-card flex h-full min-w-0 flex-col overflow-hidden p-5">
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-[var(--nm-text)]">Inference Latency</h3>
        <p className="text-[11px] text-[var(--nm-text-secondary)]">Rolling 60s Avg &amp; P95 ONNX inference time</p>
      </div>
      <div className="relative h-[230px] w-full overflow-hidden">
        {!hasData && <EmptyChart message="Submit an inference job to record real Avg & P95 latency." />}
        <canvas ref={canvasRef} className={hasData ? '' : 'hidden'} />
      </div>
    </div>
  )
}

export function TaskStatusChart({ tasks, dark }) {
  const counts = [
    tasks?.completed ?? 0,
    tasks?.running ?? 0,
    tasks?.pending ?? 0,
    tasks?.retrying ?? 0,
    tasks?.failed ?? 0,
  ]
  const total = counts.reduce((a, b) => a + b, 0)

  const { canvasRef, chartRef } = useChartInstance(
    'task-status',
    (p) => ({
      type: 'doughnut',
      data: {
        labels: ['Completed', 'Running', 'Pending', 'Retrying', 'Failed'],
        datasets: [
          {
            data: counts,
            backgroundColor: ['#10B981', '#2563EB', '#94A3B8', '#F59E0B', '#EF4444'],
            borderColor: dark ? '#111827' : '#FFFFFF',
            borderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        cutout: '66%',
        layout: { padding: { top: 4, right: 4, bottom: 4, left: 4 } },
        plugins: {
          legend: {
            position: 'bottom',
            labels: { color: p.text, padding: 10, boxWidth: 10, boxHeight: 10, usePointStyle: true, font: { size: 10.5 } },
          },
          tooltip: {
            backgroundColor: p.tooltipBg,
            padding: 10,
            cornerRadius: 8,
            callbacks: {
              label: (ctx) => {
                const v = Number(ctx.parsed)
                const pct = total > 0 ? ((v / total) * 100).toFixed(1) : '0.0'
                return `${ctx.label}: ${v} (${pct}%)`
              },
            },
          },
        },
      },
    }),
    dark,
  )

  useEffect(() => {
    const chart = chartRef.current
    if (!chart) return
    chart.data.datasets[0].data = [
      tasks?.completed ?? 0,
      tasks?.running ?? 0,
      tasks?.pending ?? 0,
      tasks?.retrying ?? 0,
      tasks?.failed ?? 0,
    ]
    chart.update('none')
  }, [tasks, dark, chartRef])

  return (
    <div className="nm-card flex h-full min-w-0 flex-col overflow-hidden p-5">
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-[var(--nm-text)]">Task Status Distribution</h3>
        <p className="text-[11px] text-[var(--nm-text-secondary)]">Mutually exclusive task states</p>
      </div>
      <div className="relative h-[230px] w-full overflow-hidden">
        {total === 0 ? (
          <EmptyChart message="No tasks recorded yet." />
        ) : (
          <>
            <canvas ref={canvasRef} />
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center pb-12">
              <span className="tabular-nums text-xl font-semibold text-[var(--nm-text)]">
                {total.toLocaleString()}
              </span>
              <span className="text-[10px] font-medium text-[var(--nm-text-secondary)]">Total tasks</span>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

export function WorkerLoadChart({ workers, dark }) {
  const [metric, setMetric] = useState('completed')
  const hasData = (workers || []).length > 0

  const { canvasRef, chartRef } = useChartInstance(
    `worker-load-${metric}`,
    (p) => ({
      type: 'bar',
      data: {
        labels: [],
        datasets: [
          {
            label: metric === 'completed' ? 'Completed Tasks' : 'Active Tasks',
            data: [],
            backgroundColor: metric === 'completed' ? '#2563EB' : '#7C3AED',
            borderRadius: 6,
            barThickness: 20,
          },
        ],
      },
      options: {
        indexAxis: 'y',
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: p.tooltipBg,
            padding: 10,
            cornerRadius: 8,
          },
        },
        scales: {
          x: {
            beginAtZero: true,
            grid: { color: p.grid },
            ticks: { color: p.text, font: { size: 10 }, precision: 0 },
          },
          y: {
            grid: { display: false },
            ticks: { color: p.text, font: { size: 11 } },
          },
        },
      },
    }),
    dark,
  )

  useEffect(() => {
    const chart = chartRef.current
    if (!chart || !workers) return
    chart.data.labels = workers.map((w) => w.worker_id)
    chart.data.datasets[0].data = workers.map((w) =>
      metric === 'completed' ? w.completed_tasks : w.active_tasks,
    )
    chart.update('none')
  }, [workers, metric, dark, chartRef])

  return (
    <div className="nm-card flex h-full flex-col p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[var(--nm-text)]">Worker Load Distribution</h3>
          <p className="text-[11px] text-[var(--nm-text-secondary)]">
            Showing actual {metric === 'completed' ? 'completed tasks' : 'in-flight active tasks'} per node
          </p>
        </div>
        <div className="inline-flex rounded-lg border border-[var(--nm-border)] bg-[var(--nm-surface-muted)] p-0.5 text-[11px]">
          <button
            type="button"
            onClick={() => setMetric('completed')}
            className={`rounded-md px-2 py-0.5 font-medium ${
              metric === 'completed' ? 'bg-[var(--nm-surface)] text-[var(--nm-blue)] shadow-sm' : 'text-[var(--nm-text-secondary)]'
            }`}
          >
            Completed
          </button>
          <button
            type="button"
            onClick={() => setMetric('active')}
            className={`rounded-md px-2 py-0.5 font-medium ${
              metric === 'active' ? 'bg-[var(--nm-surface)] text-[var(--nm-blue)] shadow-sm' : 'text-[var(--nm-text-secondary)]'
            }`}
          >
            Active
          </button>
        </div>
      </div>
      <div className="relative h-[230px] w-full overflow-hidden">
        {!hasData && <EmptyChart message="Connect workers to inspect load distribution." />}
        <canvas ref={canvasRef} className={hasData ? '' : 'hidden'} />
      </div>
    </div>
  )
}

export function WorkerPerformanceChart({ workers, dark }) {
  const [mode, setMode] = useState('latency')
  const validWorkers = useMemo(
    () => (workers || []).filter((w) => w.completed_tasks > 0 && w.avg_latency_ms > 0),
    [workers],
  )
  const hasData = validWorkers.length > 0

  const { canvasRef, chartRef } = useChartInstance(
    `worker-perf-${mode}`,
    (p) => ({
      type: 'bar',
      data: {
        labels: [],
        datasets: [
          {
            label: mode === 'latency' ? 'Avg Latency (ms)' : 'Est. Node Rate (tasks/s)',
            data: [],
            backgroundColor: mode === 'latency' ? '#2563EB' : '#10B981',
            borderRadius: 6,
            maxBarThickness: 36,
          },
          {
            label: 'Resource Score',
            data: [],
            backgroundColor: '#7C3AED',
            borderRadius: 6,
            maxBarThickness: 36,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        plugins: {
          legend: {
            position: 'top',
            align: 'end',
            labels: { color: p.text, boxWidth: 10, boxHeight: 10, usePointStyle: true, font: { size: 11 } },
          },
          tooltip: {
            backgroundColor: p.tooltipBg,
            padding: 10,
            cornerRadius: 8,
            callbacks: {
              label: (ctx) => {
                if (ctx.datasetIndex === 0) {
                  return mode === 'latency'
                    ? `Avg Latency: ${Number(ctx.parsed.y).toFixed(2)} ms`
                    : `Est. Node Rate: ${Number(ctx.parsed.y).toFixed(2)} tasks/s`
                }
                return `Resource Score: ${Number(ctx.parsed.y).toFixed(1)}`
              },
            },
          },
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: p.text, font: { size: 11 } } },
          y: {
            beginAtZero: true,
            grid: { color: p.grid },
            ticks: { color: p.text, font: { size: 10 } },
          },
        },
      },
    }),
    dark,
  )

  useEffect(() => {
    const chart = chartRef.current
    if (!chart) return
    chart.data.labels = validWorkers.map((w) => w.worker_id)
    chart.data.datasets[0].data = validWorkers.map((w) =>
      mode === 'latency' ? w.avg_latency_ms : Number((1000 / w.avg_latency_ms).toFixed(2)),
    )
    chart.data.datasets[1].data = validWorkers.map((w) => w.resource_score)
    chart.update('none')
  }, [validWorkers, mode, dark, chartRef])

  return (
    <div className="nm-card flex h-full flex-col p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[var(--nm-text)]">Worker Performance Comparison</h3>
          <p className="text-[11px] text-[var(--nm-text-secondary)]">
            {mode === 'latency'
              ? 'Measured avg latency (ms) vs resource score'
              : 'Derived rate (1000 / avg_latency_ms) vs resource score'}
          </p>
        </div>
        <div className="inline-flex rounded-lg border border-[var(--nm-border)] bg-[var(--nm-surface-muted)] p-0.5 text-[11px]">
          <button
            type="button"
            onClick={() => setMode('latency')}
            className={`rounded-md px-2 py-0.5 font-medium ${
              mode === 'latency' ? 'bg-[var(--nm-surface)] text-[var(--nm-blue)] shadow-sm' : 'text-[var(--nm-text-secondary)]'
            }`}
          >
            Latency
          </button>
          <button
            type="button"
            onClick={() => setMode('throughput')}
            className={`rounded-md px-2 py-0.5 font-medium ${
              mode === 'throughput' ? 'bg-[var(--nm-surface)] text-[var(--nm-blue)] shadow-sm' : 'text-[var(--nm-text-secondary)]'
            }`}
          >
            Throughput
          </button>
        </div>
      </div>
      <div className="relative h-[230px] w-full overflow-hidden">
        {!hasData && <EmptyChart message="Complete at least one task per worker to compare performance." />}
        <canvas ref={canvasRef} className={hasData ? '' : 'hidden'} />
      </div>
    </div>
  )
}
