const API_BASE = ''

async function handleJson(res) {
  let payload = null
  try {
    payload = await res.json()
  } catch {
    payload = null
  }
  if (!res.ok) {
    const detail = payload?.detail || `Request failed with HTTP ${res.status}`
    throw new Error(detail)
  }
  return payload
}

export async function fetchState() {
  return handleJson(await fetch(`${API_BASE}/api/state`))
}

export async function fetchMetricsHistory(rangeSeconds = 300) {
  return handleJson(
    await fetch(`${API_BASE}/api/metrics/history?range_seconds=${encodeURIComponent(rangeSeconds)}`),
  )
}

export async function fetchJobDetail(jobId) {
  return handleJson(await fetch(`${API_BASE}/api/jobs/${encodeURIComponent(jobId)}?limit=500`))
}

export async function updateAlgorithm(algorithm) {
  return handleJson(
    await fetch(`${API_BASE}/api/algorithm`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ algorithm }),
    }),
  )
}

export async function submitTextJob({ texts, jobName, algorithm }) {
  return handleJson(
    await fetch(`${API_BASE}/api/jobs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        texts,
        job_name: jobName || undefined,
        algorithm: algorithm || undefined,
        source: 'custom_text',
      }),
    }),
  )
}

export async function uploadCsvJob({ file, jobName, algorithm, textColumn }) {
  const form = new FormData()
  form.append('file', file)
  if (jobName) form.append('job_name', jobName)
  if (algorithm) form.append('algorithm', algorithm)
  if (textColumn) form.append('text_column', textColumn)
  return handleJson(
    await fetch(`${API_BASE}/api/jobs/upload-csv`, {
      method: 'POST',
      body: form,
    }),
  )
}

export async function submitSampleJob({ limit = 60, algorithm } = {}) {
  const params = new URLSearchParams({ limit: String(limit) })
  if (algorithm) params.set('algorithm', algorithm)
  return handleJson(
    await fetch(`${API_BASE}/api/sample-dataset/submit?${params.toString()}`, {
      method: 'POST',
    }),
  )
}

export async function runBenchmark(datasetSize = 30, trials = 1) {
  return handleJson(
    await fetch(
      `${API_BASE}/api/benchmarks/run?dataset_size=${encodeURIComponent(datasetSize)}&trials=${encodeURIComponent(trials)}`,
      { method: 'POST' },
    ),
  )
}

export function getExportUrl(jobId) {
  return `${API_BASE}/api/jobs/${encodeURIComponent(jobId)}/export`
}

export function getWebSocketUrl() {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${window.location.host}/ws/dashboard`
}
