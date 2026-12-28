import React from 'react'
import { Moon, Shield, ShieldAlert, Sun } from 'lucide-react'

export default function SettingsView({
  coordinator,
  summary,
  algorithm,
  onAlgorithmChange,
  busyAlgo,
  theme,
  onToggleTheme,
}) {
  const rows = [
    { label: 'Coordinator Bind', value: `${coordinator?.host || '127.0.0.1'}:${coordinator?.port || 8000}` },
    { label: 'Detected Local IP', value: coordinator?.local_ip || '127.0.0.1' },
    { label: 'LAN Mode', value: coordinator?.lan_mode ? 'Enabled (0.0.0.0)' : 'Disabled (localhost only)' },
    { label: 'Worker Auth Token', value: coordinator?.auth_required ? 'Required' : 'Not required (local mode)' },
    { label: 'Heartbeat Timeout', value: `${coordinator?.heartbeat_timeout ?? 6} s` },
    { label: 'Task Lease Duration', value: `${coordinator?.task_lease_seconds ?? 15} s` },
    { label: 'Max Retries per Task', value: `${coordinator?.max_retries ?? 3}` },
    { label: 'Unique Hosts / Cores', value: `${summary?.unique_hosts ?? 0} host(s) · ${summary?.total_cores ?? 0} logical cores` },
  ]

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <div className="nm-card p-5">
        <div className="mb-4 flex items-center gap-2">
          {coordinator?.lan_mode ? (
            <ShieldAlert className="h-4 w-4 text-amber-500" />
          ) : (
            <Shield className="h-4 w-4 text-blue-600" />
          )}
          <h3 className="text-sm font-semibold text-[var(--nm-text)]">Coordinator Configuration</h3>
        </div>
        <dl className="divide-y divide-[var(--nm-border)] text-xs">
          {rows.map((row) => (
            <div key={row.label} className="flex items-center justify-between py-2.5">
              <dt className="text-[var(--nm-text-secondary)]">{row.label}</dt>
              <dd className="tabular-nums font-medium text-[var(--nm-text)]">{row.value}</dd>
            </div>
          ))}
        </dl>
      </div>

      <div className="space-y-4">
        <div className="nm-card p-5">
          <h3 className="mb-1 text-sm font-semibold text-[var(--nm-text)]">Default Scheduling Algorithm</h3>
          <p className="mb-3 text-[11px] text-[var(--nm-text-secondary)]">
            Changes apply immediately to newly dispatched tasks across the cluster.
          </p>
          <div className="grid grid-cols-2 gap-2.5">
            {[
              { id: 'resource_aware', label: 'Resource-Aware', desc: 'Balances free CPU, RAM, and active load' },
              { id: 'round_robin', label: 'Round-Robin', desc: 'Strict cyclic turn distribution across nodes' },
            ].map((opt) => (
              <button
                key={opt.id}
                type="button"
                disabled={busyAlgo}
                onClick={() => onAlgorithmChange(opt.id)}
                className={`rounded-xl border p-3 text-left transition ${
                  algorithm === opt.id
                    ? 'border-blue-500 bg-[var(--nm-blue-soft)]'
                    : 'border-[var(--nm-border)] hover:bg-[var(--nm-surface-muted)]'
                }`}
              >
                <div className="text-xs font-semibold text-[var(--nm-text)]">{opt.label}</div>
                <div className="mt-0.5 text-[11px] text-[var(--nm-text-secondary)]">{opt.desc}</div>
              </button>
            ))}
          </div>
        </div>

        <div className="nm-card p-5">
          <h3 className="mb-1 text-sm font-semibold text-[var(--nm-text)]">Appearance</h3>
          <p className="mb-3 text-[11px] text-[var(--nm-text-secondary)]">
            Light mode is default; preference is stored locally in your browser.
          </p>
          <button type="button" onClick={onToggleTheme} className="nm-btn-secondary">
            {theme === 'dark' ? <Sun className="h-3.5 w-3.5 text-amber-400" /> : <Moon className="h-3.5 w-3.5" />}
            Switch to {theme === 'dark' ? 'Light' : 'Dark'} Theme
          </button>
        </div>
      </div>
    </div>
  )
}
