import React, { useRef, useState } from 'react'
import { Database, FileUp, Loader2, Send, Sparkles } from 'lucide-react'
import { submitSampleJob, submitTextJob, uploadCsvJob } from '../api'

export default function TaskSubmission({ algorithm, onlineWorkers, onJobSubmitted, onError }) {
  const [tab, setTab] = useState('text')
  const [textInput, setTextInput] = useState(
    'Running quantized ONNX models locally on CPU gives us impressive latency.\nThe deployment crashed repeatedly and lost all user sessions.\nAutomatic worker failover reassigned every unfinished task seamlessly.',
  )
  const [jobName, setJobName] = useState('')
  const [csvFile, setCsvFile] = useState(null)
  const [textCol, setTextCol] = useState('')
  const [sampleSize, setSampleSize] = useState(60)
  const [loading, setLoading] = useState(false)
  const [successMsg, setSuccessMsg] = useState('')
  const fileRef = useRef(null)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setSuccessMsg('')
    onError('')
    setLoading(true)
    try {
      let res
      if (tab === 'text') {
        const lines = textInput
          .split('\n')
          .map((l) => l.trim())
          .filter(Boolean)
        if (lines.length === 0) {
          throw new Error('Enter at least one line of text to classify.')
        }
        res = await submitTextJob({ texts: lines, jobName: jobName.trim(), algorithm })
      } else if (tab === 'csv') {
        if (!csvFile) {
          throw new Error('Select a .csv file to upload.')
        }
        res = await uploadCsvJob({
          file: csvFile,
          jobName: jobName.trim(),
          algorithm,
          textColumn: textCol.trim(),
        })
        setCsvFile(null)
        if (fileRef.current) fileRef.current.value = ''
      } else {
        res = await submitSampleJob({ limit: Number(sampleSize) || 60, algorithm })
      }
      setSuccessMsg(`Queued ${res.total_tasks} task(s) in ${res.job_id} using ${res.algorithm}.`)
      setJobName('')
      onJobSubmitted?.(res.job_id)
    } catch (err) {
      onError(err.message || 'Failed to submit job.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="panel p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-mesh-cyan" />
          <h2 className="text-sm font-semibold text-white">Submit Sentiment Inference Job</h2>
        </div>
        <div className="flex rounded-lg border border-slate-800 bg-navy-950 p-0.5 text-[11px]">
          {[
            { id: 'text', label: 'Custom Text' },
            { id: 'csv', label: 'Upload CSV' },
            { id: 'sample', label: 'Sample (120)' },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setTab(item.id)
                setSuccessMsg('')
              }}
              className={`rounded-md px-2.5 py-1 font-medium transition ${
                tab === item.id
                  ? 'bg-mesh-purple/20 text-white ring-1 ring-mesh-purple/40'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {onlineWorkers === 0 && (
        <div className="mb-3 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          No workers are currently online. Jobs will be persisted in the queue and dispatched automatically once a worker connects.
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-3">
        {tab === 'text' && (
          <div>
            <label className="mb-1 block text-[11px] font-medium text-slate-400">
              One text sample per line (real DistilBERT SST-2 ONNX inference)
            </label>
            <textarea
              rows={4}
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              placeholder="Enter sentences to classify..."
              className="w-full rounded-lg border border-slate-800 bg-navy-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-600 outline-none focus:border-mesh-cyan"
            />
          </div>
        )}

        {tab === 'csv' && (
          <div className="space-y-2.5">
            <div className="rounded-lg border border-dashed border-slate-700 bg-navy-950/60 p-4 text-center">
              <FileUp className="mx-auto mb-1.5 h-6 w-6 text-mesh-cyan" />
              <input
                ref={fileRef}
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
                className="mx-auto block text-xs text-slate-300 file:mr-3 file:rounded-md file:border-0 file:bg-mesh-purple/20 file:px-3 file:py-1 file:text-xs file:font-medium file:text-purple-200 hover:file:bg-mesh-purple/30"
              />
              <p className="mt-1.5 text-[11px] text-slate-500">
                UTF-8 CSV, max 5 MB / 5,000 rows. Auto-detects <code className="font-mono">text</code>,{' '}
                <code className="font-mono">review</code>, <code className="font-mono">sentence</code>, or first column.
              </p>
            </div>
            <input
              type="text"
              value={textCol}
              onChange={(e) => setTextCol(e.target.value)}
              placeholder="Optional text column name override (e.g. text)"
              className="w-full rounded-lg border border-slate-800 bg-navy-950 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-600 outline-none focus:border-mesh-cyan"
            />
          </div>
        )}

        {tab === 'sample' && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-navy-950/60 p-3">
            <div className="flex items-center gap-2.5">
              <Database className="h-5 w-5 text-mesh-purple" />
              <div>
                <div className="text-xs font-medium text-white">sample_data/sentiment_samples.csv</div>
                <div className="text-[11px] text-slate-400">120 real product, cloud, AI, and service feedback entries</div>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <label className="text-[11px] text-slate-400">Entries:</label>
              <select
                value={sampleSize}
                onChange={(e) => setSampleSize(e.target.value)}
                className="rounded border border-slate-700 bg-navy-800 px-2 py-1 text-xs text-white outline-none"
              >
                <option value={20}>20</option>
                <option value={60}>60</option>
                <option value={100}>100</option>
                <option value={120}>120 (all)</option>
              </select>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2">
          {tab !== 'sample' && (
            <input
              type="text"
              value={jobName}
              onChange={(e) => setJobName(e.target.value)}
              placeholder="Optional job label"
              className="min-w-[160px] flex-1 rounded-lg border border-slate-800 bg-navy-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-600 outline-none focus:border-mesh-cyan"
            />
          )}
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-mesh-purple to-cyan-500 px-4 py-2 text-xs font-semibold text-white shadow hover:opacity-95 disabled:opacity-60"
          >
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
            {loading ? 'Submitting...' : `Dispatch Batch (${algorithm === 'round_robin' ? 'Round-Robin' : 'Resource-Aware'})`}
          </button>
        </div>

        {successMsg && (
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs text-emerald-300">
            {successMsg}
          </div>
        )}
      </form>
    </div>
  )
}
