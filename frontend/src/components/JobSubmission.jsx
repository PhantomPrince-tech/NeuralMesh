import React, { useMemo, useRef, useState } from 'react'
import { CheckCircle2, Database, FileUp, Loader2, Send } from 'lucide-react'
import { submitSampleJob, submitTextJob, uploadCsvJob } from '../api'

export default function JobSubmission({ algorithm, onlineWorkers, onJobSubmitted, onError }) {
  const [tab, setTab] = useState('text')
  const [textInput, setTextInput] = useState(
    'Running quantized ONNX models locally on CPU gives us impressive latency.\nThe deployment crashed repeatedly and lost all user sessions.\nAutomatic worker failover reassigned every unfinished task seamlessly.',
  )
  const [jobName, setJobName] = useState('')
  const [csvFile, setCsvFile] = useState(null)
  const [dragging, setDragging] = useState(false)
  const [textCol, setTextCol] = useState('')
  const [sampleSize, setSampleSize] = useState(60)
  const [loading, setLoading] = useState(false)
  const [successMsg, setSuccessMsg] = useState('')
  const [localError, setLocalError] = useState('')
  const fileRef = useRef(null)

  const lineCount = useMemo(
    () =>
      textInput
        .split('\n')
        .map((l) => l.trim())
        .filter(Boolean).length,
    [textInput],
  )

  const totalCountLabel =
    tab === 'text' ? `${lineCount} sample(s)` : tab === 'csv' ? (csvFile ? csvFile.name : 'No file selected') : `${sampleSize} sample(s)`

  const handleFilePick = (file) => {
    setLocalError('')
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.csv')) {
      setLocalError('Only .csv files are supported.')
      return
    }
    if (file.size > 5 * 1024 * 1024) {
      setLocalError('File exceeds the 5 MB upload limit.')
      return
    }
    setCsvFile(file)
  }

  const handleDrop = (e) => {
    e.preventDefault()
    setDragging(false)
    handleFilePick(e.dataTransfer?.files?.[0] || null)
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setSuccessMsg('')
    setLocalError('')
    onError?.('')
    setLoading(true)
    try {
      let res
      if (tab === 'text') {
        const lines = textInput
          .split('\n')
          .map((l) => l.trim())
          .filter(Boolean)
        if (lines.length === 0) throw new Error('Enter at least one line of text to classify.')
        res = await submitTextJob({ texts: lines, jobName: jobName.trim(), algorithm })
      } else if (tab === 'csv') {
        if (!csvFile) throw new Error('Select or drop a .csv file to upload.')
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
      setSuccessMsg(`Dispatched ${res.total_tasks} task(s) in ${res.job_id} (${res.algorithm}).`)
      setJobName('')
      onJobSubmitted?.(res.job_id)
    } catch (err) {
      const msg = err.message || 'Failed to submit job.'
      setLocalError(msg)
      onError?.(msg)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="nm-card p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-[var(--nm-text)]">Submit Sentiment Inference Job</h3>
          <p className="text-[11px] text-[var(--nm-text-secondary)]">
            Real CPU DistilBERT SST-2 (INT8 ONNX) · Scheduler:{' '}
            <span className="font-medium text-[var(--nm-text)]">
              {algorithm === 'round_robin' ? 'Round-Robin' : 'Resource-Aware'}
            </span>
          </p>
        </div>

        <div className="inline-flex rounded-lg border border-[var(--nm-border)] bg-[var(--nm-surface-muted)] p-0.5 text-xs">
          {[
            { id: 'text', label: 'Custom Text' },
            { id: 'csv', label: 'CSV Upload' },
            { id: 'sample', label: 'Sample Dataset' },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setTab(item.id)
                setLocalError('')
                setSuccessMsg('')
              }}
              className={`rounded-md px-3 py-1 font-medium transition ${
                tab === item.id
                  ? 'bg-[var(--nm-surface)] text-[var(--nm-blue)] shadow-sm'
                  : 'text-[var(--nm-text-secondary)] hover:text-[var(--nm-text)]'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {onlineWorkers === 0 && (
        <div className="mb-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
          No workers are currently online. Submitted jobs remain queued in SQLite and dispatch automatically when a worker connects.
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-3.5">
        {tab === 'text' && (
          <div>
            <div className="mb-1 flex items-center justify-between text-[11px] text-[var(--nm-text-secondary)]">
              <label htmlFor="custom-text-area">Enter one text sample per line</label>
              <span className="tabular-nums font-medium text-[var(--nm-text)]">{totalCountLabel}</span>
            </div>
            <textarea
              id="custom-text-area"
              rows={5}
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              placeholder="Enter sentences to classify..."
              className="nm-input w-full resize-y"
            />
          </div>
        )}

        {tab === 'csv' && (
          <div className="space-y-2.5">
            <div
              onDragOver={(e) => {
                e.preventDefault()
                setDragging(true)
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={handleDrop}
              className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition ${
                dragging
                  ? 'border-blue-500 bg-[var(--nm-blue-soft)]'
                  : 'border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/50'
              }`}
            >
              <FileUp className="mb-2 h-7 w-7 text-[var(--nm-blue)]" />
              <p className="text-xs font-medium text-[var(--nm-text)]">
                Drag and drop a CSV file here, or click to browse
              </p>
              <input
                ref={fileRef}
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => handleFilePick(e.target.files?.[0] || null)}
                className="mt-3 text-xs text-[var(--nm-text-secondary)] file:mr-3 file:rounded-md file:border-0 file:bg-[var(--nm-blue-soft)] file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-[var(--nm-blue)]"
              />
              {csvFile && (
                <div className="mt-2 text-xs font-medium text-emerald-600 dark:text-emerald-400">
                  Selected: {csvFile.name} ({(csvFile.size / 1024).toFixed(1)} KB)
                </div>
              )}
              <p className="mt-2 text-[11px] text-[var(--nm-text-secondary)]">
                UTF-8 CSV · Max 5 MB / 5,000 rows · Auto-detects <code className="font-mono">text</code>, <code className="font-mono">review</code>, or first column
              </p>
            </div>
            <input
              type="text"
              value={textCol}
              onChange={(e) => setTextCol(e.target.value)}
              placeholder="Optional text column override (e.g. feedback)"
              className="nm-input w-full"
            />
          </div>
        )}

        {tab === 'sample' && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--nm-border)] bg-[var(--nm-surface-muted)]/50 p-4">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[var(--nm-purple-soft)] text-[var(--nm-purple)]">
                <Database className="h-5 w-5" />
              </div>
              <div>
                <div className="text-xs font-semibold text-[var(--nm-text)]">sample_data/sentiment_samples.csv</div>
                <div className="text-[11px] text-[var(--nm-text-secondary)]">
                  120 curated product, cloud, AI, and service feedback entries
                </div>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <label htmlFor="sample-limit" className="text-xs text-[var(--nm-text-secondary)]">
                Count
              </label>
              <select
                id="sample-limit"
                value={sampleSize}
                onChange={(e) => setSampleSize(e.target.value)}
                className="nm-input !py-1.5"
              >
                <option value={20}>20</option>
                <option value={60}>60</option>
                <option value={100}>100</option>
                <option value={120}>120 (all)</option>
              </select>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2.5">
          {tab !== 'sample' && (
            <input
              type="text"
              value={jobName}
              onChange={(e) => setJobName(e.target.value)}
              placeholder="Job name (optional)"
              className="nm-input min-w-[180px] flex-1"
            />
          )}
          <span className="nm-badge border border-[var(--nm-border)] bg-[var(--nm-surface-muted)] text-[var(--nm-text-secondary)]">
            {totalCountLabel}
          </span>
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:opacity-60"
          >
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
            {loading ? 'Submitting...' : 'Submit Job'}
          </button>
        </div>

        {localError && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300">
            {localError}
          </div>
        )}

        {successMsg && (
          <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300">
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
            <span>{successMsg}</span>
          </div>
        )}
      </form>
    </div>
  )
}
