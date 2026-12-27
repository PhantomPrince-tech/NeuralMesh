import React, { useCallback, useEffect, useRef, useState } from 'react'
import { AlertCircle, Loader2, X } from 'lucide-react'
import { fetchJobDetail, fetchState, getWebSocketUrl, updateAlgorithm } from './api'
import Header from './components/Header'
import StatsBar from './components/StatsBar'
import TopologyGraph from './components/TopologyGraph'
import WorkersPanel from './components/WorkersPanel'
import TaskSubmission from './components/TaskSubmission'
import JobsProgress from './components/JobsProgress'
import ResultsTable from './components/ResultsTable'
import EventLog from './components/EventLog'
import BenchmarkPanel from './components/BenchmarkPanel'

export default function App() {
  const [snapshot, setSnapshot] = useState(null)
  const [wsConnected, setWsConnected] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busyAlgo, setBusyAlgo] = useState(false)
  const [selectedJobId, setSelectedJobId] = useState(null)
  const [selectedJobTasks, setSelectedJobTasks] = useState(null)
  const reconnectTimer = useRef(null)
  const wsRef = useRef(null)

  const loadInitialState = useCallback(async () => {
    try {
      const data = await fetchState()
      setSnapshot(data)
      setError('')
    } catch (err) {
      setError(`Unable to reach NeuralMesh coordinator: ${err.message}`)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadInitialState()
  }, [loadInitialState])

  useEffect(() => {
    let unmounted = false

    const connect = () => {
      if (unmounted) return
      try {
        const ws = new WebSocket(getWebSocketUrl())
        wsRef.current = ws

        ws.onopen = () => {
          if (unmounted) return
          setWsConnected(true)
        }

        ws.onmessage = (event) => {
          if (unmounted) return
          try {
            const msg = JSON.parse(event.data)
            if (msg.type === 'snapshot' && msg.data) {
              setSnapshot(msg.data)
              setLoading(false)
            }
          } catch {
            // Ignore malformed messages
          }
        }

        ws.onclose = () => {
          if (unmounted) return
          setWsConnected(false)
          reconnectTimer.current = setTimeout(connect, 2000)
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
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current)
      if (wsRef.current) wsRef.current.close()
    }
  }, [])

  // Refresh selected job tasks whenever snapshot updates while a job is selected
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
        await loadInitialState()
      }
    } catch (err) {
      setError(err.message || 'Failed to switch scheduling algorithm.')
    } finally {
      setBusyAlgo(false)
    }
  }

  const coordinator = snapshot?.coordinator
  const summary = snapshot?.summary
  const workers = snapshot?.workers || []
  const jobs = snapshot?.jobs || []
  const events = snapshot?.events || []
  const benchmarks = snapshot?.benchmarks || []
  const algorithm = coordinator?.algorithm || 'resource_aware'
  const onlineWorkers = summary?.online_workers ?? 0
  const selectedJob = jobs.find((j) => j.job_id === selectedJobId) || null
  const tableResults = selectedJob && selectedJobTasks ? selectedJobTasks : snapshot?.recent_results || []

  if (loading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 text-slate-300">
        <Loader2 className="h-8 w-8 animate-spin text-mesh-cyan" />
        <p className="text-sm font-medium">Connecting to NeuralMesh coordinator...</p>
      </div>
    )
  }

  return (
    <div className="min-h-screen pb-10">
      <Header
        coordinator={coordinator}
        wsConnected={wsConnected}
        algorithm={algorithm}
        onAlgorithmChange={handleAlgorithmChange}
        busyAlgo={busyAlgo}
      />

      <main className="mx-auto max-w-[1600px] space-y-4 px-4 pt-4 sm:px-6">
        {error && (
          <div className="flex items-start justify-between gap-3 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
              <span>{error}</span>
            </div>
            <button onClick={() => setError('')} className="text-rose-300 hover:text-white">
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        <StatsBar summary={summary} />

        {/* Topology & Workers */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <TopologyGraph workers={workers} coordinator={coordinator} />
          </div>
          <div className="lg:col-span-7">
            <WorkersPanel workers={workers} />
          </div>
        </div>

        {/* Submission & Jobs */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <TaskSubmission
              algorithm={algorithm}
              onlineWorkers={onlineWorkers}
              onJobSubmitted={(id) => setSelectedJobId(id)}
              onError={setError}
            />
          </div>
          <div className="lg:col-span-7">
            <JobsProgress
              jobs={jobs}
              selectedJobId={selectedJobId}
              onSelectJob={(id) => setSelectedJobId(id === selectedJobId ? null : id)}
            />
          </div>
        </div>

        {/* Results */}
        <ResultsTable results={tableResults} selectedJob={selectedJob} />

        {/* Benchmarks & Live Events */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <BenchmarkPanel benchmarks={benchmarks} onlineWorkers={onlineWorkers} onError={setError} />
          </div>
          <div className="lg:col-span-5">
            <EventLog events={events} />
          </div>
        </div>
      </main>
    </div>
  )
}
