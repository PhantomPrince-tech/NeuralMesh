import React, { useState } from 'react'
import { BarChart3, Loader2, Play } from 'lucide-react'
import { runBenchmark } from '../api'

export default function BenchmarkPanel({ benchmarks, onlineWorkers, onError }) {
  const [running, setRunning] = useState(false)
  const [datasetSize, setDatasetSize] = useState(30)
  const latest = benchmarks?.[0] || null
  const results = latest?.results || []
  const maxTps = Math.max(1, ...results.map((r) => Number(r.throughput_tps || 0)))

  const handleRun = async () => {
    onError('')
    setRunning(true)
    try {
      await runBenchmark(Number(datasetSize) || 30)
    } catch (err) {
      onError(err.message || 'Benchmark failed.')
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="panel p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <BarChart3 className="h-4 w-4 text-mesh-cyan" />
          <h2 className="text-sm font-semibold text-white">Real Benchmark Comparison</h2>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={datasetSize}
            onChange={(e) => setDatasetSize(e.target.value)}
            disabled={running}
            className="rounded border border-slate-700 bg-navy-950 px-2 py-1 text-[11px] text-slate-200 outline-none"
          >
            <option value={20}>20 texts</option>
            <option value={30}>30 texts</option>
            <option value={60}>60 texts</option>
          </select>
          <button
            type="button"
            disabled={running || onlineWorkers === 0}
            onClick={handleRun}
            className="inline-flex items-center gap-1.5 rounded-md border border-purple-500/40 bg-purple-500/15 px-3 py-1 text-[11px] font-medium text-purple-200 hover:bg-purple-500/25 disabled:opacity-50"
          >
            {running ? <Loader2 className="h-3 w-3 animate-spin" /> : <Play className="h-3 w-3" />}
            {running ? 'Running...' : 'Run Live Comparison'}
          </button>
        </div>
      </div>

      {!latest ? (
        <div className="rounded-lg border border-dashed border-slate-800 py-8 text-center text-xs text-slate-500">
          No benchmark results recorded yet. Click <b className="text-slate-300">Run Live Comparison</b> or run{' '}
          <code className="font-mono text-mesh-cyan">python benchmarks/run_benchmark.py</code> to compare single vs
          multi-worker Round-Robin and Resource-Aware scheduling honestly.
        </div>
      ) : (
        <div className="space-y-3">
          {latest.environment?.note && (
            <div className="rounded-lg border border-slate-800 bg-navy-950/60 px-3 py-2 text-[11px] text-slate-400">
              <strong className="text-slate-200">Methodology:</strong> {latest.environment.note} Dataset:{' '}
              <code className="font-mono text-mesh-cyan">{latest.dataset_name}</code> ({latest.dataset_size} entries).
            </div>
          )}

          {/* Throughput Bars */}
          <div className="space-y-2">
            {results.map((r) => {
              const widthPct = Math.max(4, (Number(r.throughput_tps || 0) / maxTps) * 100)
              return (
                <div key={`${r.label}-${r.algorithm}`} className="space-y-1">
                  <div className="flex justify-between text-[11px]">
                    <span className="font-medium text-slate-200">{r.label}</span>
                    <span className="font-mono text-mesh-cyan">
                      {Number(r.throughput_tps).toFixed(2)} tasks/s · {Number(r.speedup_ratio || 1).toFixed(2)}x
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className={`h-full rounded-full ${
                        r.algorithm === 'resource_aware'
                          ? 'bg-gradient-to-r from-mesh-purple to-mesh-cyan'
                          : 'bg-cyan-500/80'
                      }`}
                      style={{ width: `${widthPct}%` }}
                    />
                  </div>
                </div>
              )
            })}
          </div>

          {/* Exact Metrics Table */}
          <div className="overflow-x-auto rounded-lg border border-slate-800/70">
            <table className="w-full text-left text-[11px]">
              <thead className="bg-navy-950 text-[10px] uppercase tracking-wider text-slate-400">
                <tr className="border-b border-slate-800">
                  <th className="px-3 py-2">Scenario</th>
                  <th className="px-3 py-2 text-right">Time (s)</th>
                  <th className="px-3 py-2 text-right">Tasks/s</th>
                  <th className="px-3 py-2 text-right">Avg Lat (ms)</th>
                  <th className="px-3 py-2 text-right">Speedup</th>
                  <th className="px-3 py-2 text-right">Done %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/50 font-mono">
                {results.map((r) => (
                  <tr key={`tbl-${r.label}-${r.algorithm}`} className="hover:bg-navy-800/40">
                    <td className="px-3 py-1.5 font-sans text-slate-200">{r.label}</td>
                    <td className="px-3 py-1.5 text-right text-slate-300">{Number(r.total_time_s).toFixed(3)}</td>
                    <td className="px-3 py-1.5 text-right text-mesh-cyan">{Number(r.throughput_tps).toFixed(2)}</td>
                    <td className="px-3 py-1.5 text-right text-slate-300">{Number(r.avg_latency_ms).toFixed(2)}</td>
                    <td className="px-3 py-1.5 text-right text-purple-300">{Number(r.speedup_ratio || 1).toFixed(2)}x</td>
                    <td className="px-3 py-1.5 text-right text-emerald-300">{Number(r.completion_rate).toFixed(1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
