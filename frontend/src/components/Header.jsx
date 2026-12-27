import React from 'react'
import { Cpu, Network, Radio, Shield, ShieldAlert, Sliders } from 'lucide-react'

export default function Header({ coordinator, wsConnected, algorithm, onAlgorithmChange, busyAlgo }) {
  const lanMode = coordinator?.lan_mode
  const modes = coordinator?.deployment_modes || []

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-navy-950/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-mesh-purple to-mesh-cyan shadow-md shadow-purple-900/40">
            <Network className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-bold tracking-tight text-white">NeuralMesh</h1>
              <span className="hidden rounded border border-slate-700 bg-navy-800 px-1.5 py-0.5 font-mono text-[10px] text-mesh-cyan sm:inline">
                ONNX CPU MESH
              </span>
            </div>
            <p className="text-xs text-slate-400">
              Distributed AI Computing Network
              {modes.length > 0 && (
                <span className="ml-2 text-slate-500">
                  · {modes.join(', ')}
                </span>
              )}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* Scheduler Selector */}
          <div className="flex items-center gap-2 rounded-lg border border-slate-800 bg-navy-900 px-2.5 py-1.5">
            <Sliders className="h-3.5 w-3.5 text-mesh-purple" />
            <label htmlFor="algo-select" className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
              Scheduler
            </label>
            <select
              id="algo-select"
              value={algorithm}
              disabled={busyAlgo}
              onChange={(e) => onAlgorithmChange(e.target.value)}
              className="rounded bg-navy-800 px-2 py-0.5 text-xs font-medium text-slate-100 outline-none ring-1 ring-slate-700 focus:ring-mesh-cyan disabled:opacity-60"
            >
              <option value="resource_aware">Resource-Aware</option>
              <option value="round_robin">Round-Robin</option>
            </select>
          </div>

          {/* Security Mode Badge */}
          <span
            className={`badge border ${
              lanMode
                ? 'border-amber-500/40 bg-amber-500/10 text-amber-300'
                : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
            }`}
            title={
              lanMode
                ? `LAN mode enabled (${coordinator?.host}:${coordinator?.port}) — token auth active`
                : 'Localhost mode (127.0.0.1) — safe local testing'
            }
          >
            {lanMode ? <ShieldAlert className="h-3 w-3" /> : <Shield className="h-3 w-3" />}
            {lanMode ? 'LAN Mode' : 'Local Mode'}
          </span>

          {/* WebSocket Live Indicator */}
          <span
            className={`badge border font-mono ${
              wsConnected
                ? 'border-cyan-500/40 bg-cyan-500/10 text-mesh-cyan'
                : 'border-rose-500/40 bg-rose-500/10 text-rose-300'
            }`}
          >
            <Radio className="h-3 w-3" />
            {wsConnected ? 'LIVE WS' : 'RECONNECTING'}
          </span>
        </div>
      </div>
    </header>
  )
}
