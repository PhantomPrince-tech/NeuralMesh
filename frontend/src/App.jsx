import React, { useCallback, useEffect, useRef, useState } from 'react'
import { AlertCircle, Loader2, X } from 'lucide-react'
import { fetchJobDetail, fetchMetricsHistory, fetchState, getWebSocketUrl, updateAlgorithm } from './api'
import Sidebar, { NAV_ITEMS } from './components/Sidebar'
import TopBar from './components/TopBar'
import KpiCards from './components/KpiCards'
import TopologyGraph from './components/TopologyGraph'
import {
  CpuRamChart,
  LatencyChart,
  RangeSelector,
  TaskStatusChart,
  ThroughputChart,
  WorkerLoadChart,
  WorkerPerformanceChart,
} from './components/TelemetryCharts'
import WorkersTable from './components/WorkersTable'
import JobSubmission from './components/JobSubmission'
import JobsHistory from './components/JobsHistory'
import BenchmarkPanel from './components/BenchmarkPanel'
import EventTimeline from './components/EventTimeline'
import SettingsView from './components/SettingsView'

export default function App() {
  const [activeTab, setActiveTab] = useState('overview')
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem('nm-theme') === 'dark' ? 'dark' : 'light'
    } catch {
      return 'light'
    }
  })

  const [snapshot, setSnapshot] = useState(null)
  const [history, setHistory] = useState([])
  const [rangeSeconds, setRangeSeconds] = useState(300)
  const [wsConnected, setWsConnected] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busyAlgo, setBusyAlgo] = useState(false)
  const [selectedJobId, setSelectedJobId] = useState(null)
  const [selectedJobTasks, setSelectedJobTasks] = useState(null)

  const reconnectTimer = useRef(null)
  const wsRef = useRef(null)
  const wsMountedRef = useRef(false)
  const dark = theme === 'dark'

  // Apply light/dark class on <html>
  useEffect(() => {
    const root = document.documentElement
    if (dark) {
      root.classList.add('dark')
    } else {
      root.classList.remove('dark')
    }
    try {
      localStorage.setItem('nm-theme', theme)
    } catch {
      // ignore storage errors
    }
  }, [dark])

  const loadSnapshot = useCallback(async () => {
    try {
      const data = await fetchState()
      setSnapshot(data)
      if (Array.isArray(data.telemetry_history)) {
        setHistory(data.telemetry_history)
      }
      setError('')
    } catch (err) {
      setError(`Unable to reach NeuralMesh coordinator: ${err.message}`)
    } finally {
      setLoading(false)
    }
  }, [])

  const loadRangeHistory = useCallback(async (seconds) => {
    try {
      const res = await fetchMetricsHistory(seconds)
      if (Array.isArray(res.points)) {
        setHistory(res.points)
      }
    } catch {
      // Fallback to snapshot telemetry_history
    }
  }, [])

  useEffect(() => {
    loadSnapshot()
  }, [loadSnapshot])

  useEffect(() => {
    loadRangeHistory(rangeSeconds)
  }, [rangeSeconds, loadRangeHistory])

  // Single deduplicated WebSocket connection with automatic reconnect
  useEffect(() => {
    if (wsMountedRef.current) return
    wsMountedRef.current = true
    let unmounted = false

    const connect = () => {
      if (unmounted) return
      if (wsRef.current && (wsRef.current.readyState === WebSocket.OPEN || wsRef.current.readyState === WebSocket.CONNECTING)) {
        return
      }
      try {
        const ws = new WebSocket(getWebSocketUrl())
        wsRef.current = ws

        ws.onopen = () => {
          if (!unmounted) setWsConnected(true)
        }
        ws.onmessage = (event) => {
          if (unmounted) return
          try {
            const msg = JSON.parse(event.data)
            if (msg.type === 'snapshot' && msg.data) {
              setSnapshot(msg.data)
              setLoading(false)
              if (Array.isArray(msg.data.telemetry_history) && msg.data.telemetry_history.length > 0) {
                setHistory((prev) => {
                  const latestPoints = msg.data.telemetry_history
                  const cutoff = Date.now() / 1000 - rangeSeconds
                  if (rangeSeconds <= 300) {
                    return latestPoints.filter((p) => p.timestamp >= cutoff)
                  }
                  const seen = new Set(prev.map((p) => p.timestamp))
                  const merged = [...prev]
                  for (const pt of latestPoints) {
                    if (!seen.has(pt.timestamp)) merged.push(pt)
                  }
                  return merged.filter((p) => p.timestamp >= cutoff).slice(-3600)
                })
              }
            }
          } catch {
            // ignore malformed payload
          }
        }
        ws.onclose = () => {
          wsRef.current = null
          if (!unmounted) {
            setWsConnected(false)
            reconnectTimer.current = setTimeout(connect, 2000)
          }
        }
        ws.onerror = () => {
          ws.close()
        }
      } catch {
        setWsConnected(false)
        reconnectTimer.current = setTimeout(connect, 2500)
      }
    }

    connect()
    return () => {
      unmounted = true
      wsMountedRef.current = false
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current)
      if (wsRef.current) {
        wsRef.current.close()
        wsRef.current = null
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Fetch tasks when a job row is expanded
  useEffect(() => {
    if (!selectedJobId) {
      setSelectedJobTasks(null)
      return
    }
    let cancelled = false
    fetchJobDetail(selectedJobId)
      .then((detail) => {
        if (!cancelled) setSelectedJobTasks(detail.tasks || [])
      })
      .catch(() => {
        if (!cancelled) setSelectedJobTasks(null)
      })
    return () => {
      cancelled = true
    }
  }, [selectedJobId, snapshot?.timestamp])

  const handleAlgorithmChange = async (nextAlgo) => {
    setBusyAlgo(true)
    setError('')
    try {
      await updateAlgorithm(nextAlgo)
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        wsRef.current.send('refresh')
      } else {
        await loadSnapshot()
      }
    } catch (err) {
      setError(err.message || 'Failed to update scheduling algorithm.')
    } finally {
      setBusyAlgo(false)
    }
  }

  const handleRefresh = () => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send('refresh')
    } else {
      loadSnapshot()
    }
    loadRangeHistory(rangeSeconds)
  }

  const coordinator = snapshot?.coordinator
  const summary = snapshot?.summary
  const workers = snapshot?.workers || []
  const jobs = snapshot?.jobs || []
  const events = snapshot?.events || []
  const benchmarks = snapshot?.benchmarks || []
  const dispatchPulses = snapshot?.dispatch_pulses || []
  const algorithm = coordinator?.algorithm || 'resource_aware'
  const onlineWorkers = summary?.online_workers ?? 0
  const currentTitle = NAV_ITEMS.find((item) => item.id === activeTab)?.label || 'Overview'

  if (loading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-[var(--nm-bg)] text-[var(--nm-text-secondary)]">
        <Loader2 className="h-7 w-7 animate-spin text-blue-600" />
        <p className="text-sm font-medium">Connecting to NeuralMesh coordinator…</p>
      </div>
    )
  }

  return (
    <div className="flex min-h-screen bg-[var(--nm-bg)] text-[var(--nm-text)]">
      <Sidebar
        activeTab={activeTab}
        onSelect={setActiveTab}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        onlineWorkers={onlineWorkers}
        totalWorkers={summary?.total_workers ?? 0}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          title={currentTitle}
          coordinator={coordinator}
          wsConnected={wsConnected}
          algorithm={algorithm}
          onAlgorithmChange={handleAlgorithmChange}
          busyAlgo={busyAlgo}
          lastUpdated={snapshot?.timestamp}
          onRefresh={handleRefresh}
          theme={theme}
          onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
        />

        <main className="mx-auto w-full max-w-[1680px] flex-1 space-y-5 p-4 sm:p-6">
          {error && (
            <div className="flex items-start justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-200">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-500" />
                <span>{error}</span>
              </div>
              <button type="button" onClick={() => setError('')} className="hover:opacity-75">
                <X className="h-4 w-4" />
              </button>
            </div>
          )}

          {/* OVERVIEW — exact requested 6-row layout */}
          {activeTab === 'overview' && (
            <div className="space-y-5">
              {/* Row 1: Six compact KPI cards */}
              <KpiCards summary={summary} history={history} />

              {/* Row 2: Network topology (45%) + CPU & Memory chart (55%) */}
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                <div className="lg:col-span-5">
                  <TopologyGraph
                    workers={workers}
                    coordinator={coordinator}
                    dispatchPulses={dispatchPulses}
                  />
                </div>
                <div className="lg:col-span-7">
                  <CpuRamChart
                    history={history}
                    rangeSeconds={rangeSeconds}
                    onRangeChange={setRangeSeconds}
                    dark={dark}
                  />
                </div>
              </div>

              {/* Row 3: Throughput, Latency, Task Status Doughnut */}
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
                <ThroughputChart history={history} dark={dark} />
                <LatencyChart history={history} dark={dark} />
                <TaskStatusChart tasks={summary?.tasks} dark={dark} />
              </div>

              {/* Row 4: Worker load distribution + Worker performance */}
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                <WorkerLoadChart workers={workers} dark={dark} />
                <WorkerPerformanceChart workers={workers} dark={dark} />
              </div>

              {/* Row 5: Connected worker nodes table */}
              <WorkersTable workers={workers} />

              {/* Row 6: Recent jobs + Live activity */}
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                <div className="lg:col-span-7">
                  <JobsHistory
                    jobs={jobs}
                    selectedJobId={selectedJobId}
                    onSelectJob={setSelectedJobId}
                    selectedJobTasks={selectedJobTasks}
                    maxItems={5}
                  />
                </div>
                <div className="lg:col-span-5">
                  <EventTimeline events={events} compact />
                </div>
              </div>
            </div>
          )}

          {activeTab === 'topology' && (
            <TopologyGraph
              workers={workers}
              coordinator={coordinator}
              dispatchPulses={dispatchPulses}
              expanded
            />
          )}

          {activeTab === 'workers' && (
            <div className="space-y-5">
              <KpiCards summary={summary} history={history} />
              <WorkersTable workers={workers} />
            </div>
          )}

          {activeTab === 'submit' && (
            <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
              <div className="xl:col-span-6">
                <JobSubmission
                  algorithm={algorithm}
                  onlineWorkers={onlineWorkers}
                  onJobSubmitted={(id) => setSelectedJobId(id)}
                  onError={setError}
                />
              </div>
              <div className="xl:col-span-6">
                <JobsHistory
                  jobs={jobs}
                  selectedJobId={selectedJobId}
                  onSelectJob={setSelectedJobId}
                  selectedJobTasks={selectedJobTasks}
                  maxItems={5}
                />
              </div>
            </div>
          )}

          {activeTab === 'jobs' && (
            <JobsHistory
              jobs={jobs}
              selectedJobId={selectedJobId}
              onSelectJob={setSelectedJobId}
              selectedJobTasks={selectedJobTasks}
            />
          )}

          {activeTab === 'analytics' && (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-[var(--nm-text-secondary)]">
                  Real timestamped metrics collected in bounded coordinator memory (up to 1 hour / 3,600 samples).
                </p>
                <RangeSelector value={rangeSeconds} onChange={setRangeSeconds} />
              </div>
              <CpuRamChart
                history={history}
                rangeSeconds={rangeSeconds}
                onRangeChange={setRangeSeconds}
                dark={dark}
              />
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                <ThroughputChart history={history} dark={dark} />
                <LatencyChart history={history} dark={dark} />
              </div>
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
                <TaskStatusChart tasks={summary?.tasks} dark={dark} />
                <WorkerLoadChart workers={workers} dark={dark} />
                <WorkerPerformanceChart workers={workers} dark={dark} />
              </div>
            </div>
          )}

          {activeTab === 'benchmarks' && (
            <BenchmarkPanel
              benchmarks={benchmarks}
              onlineWorkers={onlineWorkers}
              dark={dark}
              onError={setError}
            />
          )}

          {activeTab === 'logs' && <EventTimeline events={events} />}

          {activeTab === 'settings' && (
            <SettingsView
              coordinator={coordinator}
              summary={summary}
              algorithm={algorithm}
              onAlgorithmChange={handleAlgorithmChange}
              busyAlgo={busyAlgo}
              theme={theme}
              onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
            />
          )}
        </main>
      </div>
    </div>
  )
}
