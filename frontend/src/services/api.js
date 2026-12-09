const TOKEN_KEY = 'forestvigil_token'

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token)
  } else {
    localStorage.removeItem(TOKEN_KEY)
  }
}

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')

export function resolveApiUrl(path) {
  if (!path) return path
  if (/^https?:\/\//i.test(path)) return path
  return `${API_BASE_URL}${path}`
}

async function request(path, options = {}) {
  const token = getStoredToken()
  const headers = { ...(options.headers || {}) }

  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }

  const res = await fetch(resolveApiUrl(path), { ...options, headers })

  if (res.status === 401 && !path.includes('/api/auth/login')) {
    setStoredToken(null)
    window.dispatchEvent(new Event('forestvigil:unauthorized'))
  }

  if (res.status === 204) {
    return null
  }

  let data = null
  const text = await res.text()
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = { detail: text }
    }
  }

  if (!res.ok) {
    const message = data?.detail || `Request failed (${res.status})`
    throw new Error(typeof message === 'string' ? message : JSON.stringify(message))
  }

  return data
}

function toQueryString(params = {}) {
  const qs = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '' && v !== 'all') {
      qs.set(k, String(v))
    }
  })
  const query = qs.toString()
  return query ? `?${query}` : ''
}

export const api = {
  health: () => request('/api/health'),

  // Authentication
  login: (email, password) =>
    request('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  register: (payload) =>
    request('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  logout: () => request('/api/auth/logout', { method: 'POST' }),
  me: () => request('/api/auth/me'),

  updateProfile: (payload) =>
    request('/api/auth/profile', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  changePassword: (payload) =>
    request('/api/auth/change-password', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Dashboard & Reports
  getDashboardStats: () => request('/api/dashboard/stats'),
  getDashboardOverview: (params = {}) =>
    request(`/api/dashboard/overview${toQueryString(params)}`),
  getSummary: () => request('/api/reports/summary'),
  getAnalytics: () => request('/api/reports/analytics'),

  // Monitoring & Satellite
  getSectors: () => request('/api/monitoring/sectors'),
  createSector: (payload) =>
    request('/api/monitoring/sectors', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateSector: (id, payload) =>
    request(`/api/monitoring/sectors/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  getCameraTraps: () => request('/api/monitoring/camera-traps'),
  getFirmsHotspots: () => request('/api/satellite/firms'),
  syncFirmsNow: () => request('/api/satellite/firms/sync', { method: 'POST' }),
  getFirmsHistory: () => request('/api/satellite/firms/history'),
  getSentinel2Metadata: () => request('/api/satellite/sentinel2'),
  getSatelliteObservations: (sectorId) =>
    request(`/api/satellite/observations${toQueryString({ sector_id: sectorId })}`),
  getSatelliteComparisons: (sectorId) =>
    request(`/api/satellite/comparisons${toQueryString({ sector_id: sectorId })}`),
  getDeforestationCandidates: (params) =>
    request(`/api/satellite/deforestation/candidates${toQueryString(params)}`),
  compareDeforestationScenes: (payload) =>
    request('/api/satellite/deforestation/compare', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  reviewDeforestationComparison: (comparisonId, payload) =>
    request(`/api/satellite/deforestation/comparisons/${comparisonId}/review`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  getLandslideCandidates: (params) =>
    request(`/api/satellite/landslide/candidates${toQueryString(params)}`),
  compareLandslideScenes: (payload) =>
    request('/api/satellite/landslide/compare', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  reviewLandslideComparison: (comparisonId, payload) =>
    request(`/api/satellite/landslide/comparisons/${comparisonId}/review`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  searchSentinel2Imagery: (payload) =>
    request('/api/satellite/sentinel2/search', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getEarthEngineStatus: () => request('/api/satellite/earth-engine'),
  getModelRegistry: () => request('/api/detection/models'),

  // Background Automation & Wildlife Pipeline
  getAutomationStatus: () => request('/api/automation/status'),
  triggerSyncNow: (jobName = 'all') =>
    request(`/api/automation/sync-now/${jobName}`, { method: 'POST' }),
  getWildlifeStatus: () => request('/api/wildlife/status'),
  getCameraTrapSubmissions: (params = {}) =>
    request(`/api/wildlife/submissions${toQueryString(params)}`),
  detectWildlifeCameraTrap: (formData) =>
    request('/api/wildlife/detect', { method: 'POST', body: formData }),
  uploadWildlifeCameraTrap: (formData) =>
    request('/api/wildlife/camera-trap/upload', { method: 'POST', body: formData }),
  submitManualWildlifeReport: (formData) =>
    request('/api/wildlife/reports/manual', { method: 'POST', body: formData }),
  reviewWildlifeSubmission: (submissionId, payload) =>
    request(`/api/wildlife/submissions/${submissionId}/review`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  ingestCameraTrap: (formData) =>
    request('/api/wildlife/ingest', { method: 'POST', body: formData }),
  submitWildlifeFieldReport: (payload) =>
    request('/api/wildlife/field-report', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Incidents
  getIncidents: (params = {}) => request(`/api/incidents${toQueryString(params)}`),
  getIncident: (id) => request(`/api/incidents/${id}`),

  createIncident: (payload) =>
    request('/api/incidents', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateIncident: (id, payload) =>
    request(`/api/incidents/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  updateIncidentStatus: (id, payload) =>
    request(`/api/incidents/${id}/status`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  deleteIncident: (id) =>
    request(`/api/incidents/${id}`, { method: 'DELETE' }),

  // Alerts
  getAlerts: (params = {}) => request(`/api/alerts${toQueryString(params)}`),
  getUnreadAlertCount: () => request('/api/alerts/unread-count'),
  createAlert: (payload) =>
    request('/api/alerts', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  markAlertRead: (id) => request(`/api/alerts/${id}/read`, { method: 'PATCH' }),
  markAllAlertsRead: () => request('/api/alerts/read-all', { method: 'PATCH' }),

  // Map & Geo
  getMapIncidents: (params = {}) =>
    request(`/api/map/incidents${toQueryString(params)}`),

  // Image Uploads & ML Detection Pipeline
  uploadImage: (imageType, formData) =>
    request(`/api/uploads/${imageType}`, { method: 'POST', body: formData }),
  getUploadedImages: (imageType) =>
    request(`/api/uploads${toQueryString({ image_type: imageType })}`),
  analyzeDetection: (formData) =>
    request('/api/detection/analyze', { method: 'POST', body: formData }),

  // OpenCV Baseline Analysis Endpoints
  analyzeFire: (formData) =>
    request('/api/analysis/fire', { method: 'POST', body: formData }),
  analyzeDeforestation: (formData) =>
    request('/api/analysis/deforestation', { method: 'POST', body: formData }),
  analyzeLandslide: (formData) =>
    request('/api/analysis/landslide', { method: 'POST', body: formData }),
  analyzeWildlife: (formData) =>
    request('/api/analysis/wildlife', { method: 'POST', body: formData }),
}
