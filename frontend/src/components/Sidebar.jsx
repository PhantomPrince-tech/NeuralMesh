import React from 'react'
import {
  Activity,
  BarChart3,
  ChevronLeft,
  ChevronRight,
  Cpu,
  History,
  LayoutDashboard,
  Network,
  ScrollText,
  Send,
  Settings,
  X,
} from 'lucide-react'

export const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'topology', label: 'Network Topology', icon: Network },
  { id: 'workers', label: 'Worker Nodes', icon: Cpu },
  { id: 'submit', label: 'Submit Job', icon: Send },
  { id: 'jobs', label: 'Job History', icon: History },
  { id: 'analytics', label: 'Performance Analytics', icon: Activity },
  { id: 'benchmarks', label: 'Scheduler Comparison', icon: BarChart3 },
  { id: 'logs', label: 'System Logs', icon: ScrollText },
  { id: 'settings', label: 'Settings', icon: Settings },
]

export default function Sidebar({
  activeTab,
  onSelect,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  onlineWorkers,
  totalWorkers,
}) {
  const content = (
    <div className="flex h-full flex-col">
      {/* Brand */}
      <div className="flex h-16 items-center justify-between border-b border-[var(--nm-border)] px-4">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm">
            <Network className="h-4 w-4" />
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold tracking-tight text-[var(--nm-text)]">
                NeuralMesh
              </div>
              <div className="truncate text-[10px] font-medium text-[var(--nm-text-secondary)]">
                AI Compute Network
              </div>
            </div>
          )}
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded-md p-1 text-[var(--nm-text-secondary)] hover:bg-[var(--nm-surface-muted)] lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Nav Items */}
      <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
          const active = activeTab === id
          return (
            <button
              key={id}
              type="button"
              onClick={() => {
                onSelect(id)
                onCloseMobile?.()
              }}
              title={collapsed ? label : undefined}
              className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] font-medium transition ${
                active
                  ? 'bg-[var(--nm-blue-soft)] text-[var(--nm-blue)]'
                  : 'text-[var(--nm-text-secondary)] hover:bg-[var(--nm-surface-muted)] hover:text-[var(--nm-text)]'
              } ${collapsed ? 'justify-center px-2' : ''}`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span className="truncate">{label}</span>}
            </button>
          )
        })}
      </nav>

      {/* Footer status & collapse toggle */}
      <div className="border-t border-[var(--nm-border)] p-3">
        {!collapsed && (
          <div className="mb-2.5 rounded-lg border border-[var(--nm-border)] bg-[var(--nm-surface-muted)] px-3 py-2">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-medium text-[var(--nm-text-secondary)]">Mesh Nodes</span>
              <span className="tabular-nums font-semibold text-[var(--nm-text)]">
                {onlineWorkers}/{totalWorkers}
              </span>
            </div>
            <div className="mt-1 flex items-center gap-1.5 text-[10px] text-[var(--nm-text-secondary)]">
              <span
                className={`h-1.5 w-1.5 rounded-full ${onlineWorkers > 0 ? 'bg-emerald-500' : 'bg-rose-500'}`}
              />
              <span>{onlineWorkers > 0 ? 'Ready for inference' : 'No active workers'}</span>
            </div>
          </div>
        )}
        <button
          type="button"
          onClick={onToggleCollapse}
          className="hidden w-full items-center justify-center gap-1.5 rounded-lg border border-[var(--nm-border)] py-1.5 text-xs font-medium text-[var(--nm-text-secondary)] transition hover:bg-[var(--nm-surface-muted)] hover:text-[var(--nm-text)] lg:flex"
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronLeft className="h-3.5 w-3.5" />}
          {!collapsed && <span>Collapse</span>}
        </button>
      </div>
    </div>
  )

  return (
    <>
      {/* Desktop sidebar */}
      <aside
        className={`hidden shrink-0 border-r border-[var(--nm-border)] bg-[var(--nm-surface)] transition-[width] duration-200 lg:sticky lg:top-0 lg:block lg:h-screen ${
          collapsed ? 'w-[68px]' : 'w-[244px]'
        }`}
      >
        {content}
      </aside>

      {/* Mobile overlay drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/40" onClick={onCloseMobile} />
          <aside className="relative z-10 h-full w-64 border-r border-[var(--nm-border)] bg-[var(--nm-surface)] shadow-xl">
            {content}
          </aside>
        </div>
      )}
    </>
  )
}
