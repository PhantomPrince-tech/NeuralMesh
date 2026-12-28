import React from 'react'
import { Menu, Moon, RefreshCw, Shield, ShieldAlert, Sun } from 'lucide-react'

function formatTimestamp(ts) {
  if (!ts) return '—'
  try {
    return new Date(ts * 1000).toLocaleTimeString([], { hour12: false })
  } catch {
    return '—'
  }
}

export default function TopBar({
  title,
  coordinator,
  wsConnected,
  algorithm,
  onAlgorithmChange,
  busyAlgo,
  lastUpdated,
  onRefresh,
  theme,
  onToggleTheme,
  onOpenMobileMenu,
}) {
  const lanMode = coordinator?.lan_mode
  const modes = coordinator?.deployment_modes || []
  const modeLabel =
    modes.length > 0
      ? modes.map((m) => (m === 'lan-distributed' ? 'LAN Distributed' : 'Local Multi-Process')).join(' + ')
      : lanMode
        ? 'LAN Mode'
        : 'Localhost Mode'

  return (
    <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between gap-3 border-b border-[var(--nm-border)] bg-[var(--nm-surface)] px-4 shadow-[0_1px_2px_rgba(15,23,42,0.05)] sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="rounded-lg border border-[var(--nm-border)] p-1.5 text-[var(--nm-text-secondary)] hover:bg-[var(--nm-surface-muted)] lg:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-4 w-4" />
        </button>
        <div className="min-w-0">
          <h1 className="truncate text-base font-semibold tracking-tight text-[var(--nm-text)] sm:text-lg">
            {title}
          </h1>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {/* Live Connection Indicator */}
        <span
          className={`nm-badge border ${
            wsConnected
              ? 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300'
              : 'border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300'
          }`}
        >
          <span className={`h-1.5 w-1.5 rounded-full ${wsConnected ? 'bg-emerald-500' : 'bg-rose-500'}`} />
          {wsConnected ? 'Live' : 'Reconnecting'}
        </span>

        {/* Execution Mode */}
        <span
          className="nm-badge hidden border border-[var(--nm-border)] bg-[var(--nm-surface-muted)] text-[var(--nm-text-secondary)] md:inline-flex"
          title={lanMode ? 'LAN binding enabled with token auth' : 'Bound to 127.0.0.1'}
        >
          {lanMode ? <ShieldAlert className="h-3 w-3 text-amber-500" /> : <Shield className="h-3 w-3 text-blue-600" />}
          {modeLabel}
        </span>

        {/* Scheduler Dropdown */}
        <div className="flex items-center gap-1.5 rounded-lg border border-[var(--nm-border)] bg-[var(--nm-surface)] px-2.5 py-1">
          <label htmlFor="topbar-algo" className="hidden text-[11px] font-medium text-[var(--nm-text-secondary)] sm:inline">
            Scheduler
          </label>
          <select
            id="topbar-algo"
            value={algorithm}
            disabled={busyAlgo}
            onChange={(e) => onAlgorithmChange(e.target.value)}
            className="bg-transparent text-xs font-medium text-[var(--nm-text)] outline-none disabled:opacity-60"
          >
            <option value="resource_aware" className="bg-white text-slate-900 dark:bg-slate-900 dark:text-white">
              Resource-Aware
            </option>
            <option value="round_robin" className="bg-white text-slate-900 dark:bg-slate-900 dark:text-white">
              Round-Robin
            </option>
          </select>
        </div>

        {/* Last Updated */}
        <span className="hidden tabular-nums text-[11px] text-[var(--nm-text-secondary)] xl:inline">
          Updated {formatTimestamp(lastUpdated)}
        </span>

        {/* Refresh */}
        <button
          type="button"
          onClick={onRefresh}
          className="nm-btn-secondary !px-2 !py-1.5"
          title="Refresh snapshot"
          aria-label="Refresh snapshot"
        >
          <RefreshCw className="h-3.5 w-3.5" />
        </button>

        {/* Light / Dark Toggle */}
        <button
          type="button"
          onClick={onToggleTheme}
          className="nm-btn-secondary !px-2 !py-1.5"
          title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          aria-label="Toggle theme"
        >
          {theme === 'dark' ? <Sun className="h-3.5 w-3.5 text-amber-400" /> : <Moon className="h-3.5 w-3.5" />}
        </button>
      </div>
    </header>
  )
}
