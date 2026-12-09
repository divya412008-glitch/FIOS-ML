export const CATEGORY_META = {
  forest_fire: {
    label: 'Forest Fire',
    short: 'Fire',
    color: '#795B45',
    bg: '#F5D8C9',
    text: '#5D3E2B',
    markerColor: '#9E5A3E',
  },
  deforestation: {
    label: 'Deforestation',
    short: 'Deforestation',
    color: '#795B45',
    bg: '#EFE8DF',
    text: '#5B4331',
    markerColor: '#795B45',
  },
  landslide: {
    label: 'Landslide',
    short: 'Landslide',
    color: '#8C6B4F',
    bg: '#F4E6D6',
    text: '#67492E',
    markerColor: '#A17449',
  },
  wildlife_sighting: {
    label: 'Wildlife Sighting',
    short: 'Wildlife',
    color: '#344B36',
    bg: '#DCE9D5',
    text: '#344B36',
    markerColor: '#344B36',
  },
  injured_animal: {
    label: 'Injured Animal',
    short: 'Animal Injury',
    color: '#8A5743',
    bg: '#F5D8C9',
    text: '#673E2E',
    markerColor: '#8A5743',
  },
  poaching_alert: {
    label: 'Hunting & Poaching',
    short: 'Poaching',
    color: '#634031',
    bg: '#F1D0C0',
    text: '#4F3022',
    markerColor: '#634031',
  },
}

export const STATUS_META = {
  pending: { label: 'Pending Review', bg: '#F5D8C9', text: '#795B45', dot: '#795B45' },
  verified: { label: 'Verified', bg: '#DCE9D5', text: '#344B36', dot: '#344B36' },
  responding: { label: 'Responding', bg: '#E6EFE0', text: '#344B36', dot: '#A7BE9A' },
  resolved: { label: 'Resolved', bg: '#EFEFE9', text: '#77796F', dot: '#77796F' },
  rejected: { label: 'False / Rejected', bg: '#F3EEEA', text: '#795B45', dot: '#A7BE9A' },
}

export const SEVERITY_META = {
  critical: { label: 'Critical', bg: '#F5D8C9', text: '#633B2A' },
  high: { label: 'High', bg: '#F5E5D9', text: '#795B45' },
  medium: { label: 'Medium', bg: '#DCE9D5', text: '#344B36' },
  low: { label: 'Low', bg: '#EFF3EB', text: '#77796F' },
}

export function formatDateTime(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatCoords(lat, lng) {
  if (lat === undefined || lng === undefined) return '—'
  return `${Number(lat).toFixed(4)}° N, ${Number(lng).toFixed(4)}° E`
}

export function parseMetadata(jsonStr) {
  if (!jsonStr) return {}
  try {
    return typeof jsonStr === 'string' ? JSON.parse(jsonStr) : jsonStr
  } catch {
    return {}
  }
}

export function exportIncidentsCsv(incidents, filename = 'forestvigil_incidents.csv') {
  const headers = [
    'Code',
    'Title',
    'Category',
    'Severity',
    'Status',
    'Confidence',
    'Data Source',
    'Demo Record',
    'Location',
    'Latitude',
    'Longitude',
    'Detected At',
    'Assigned Unit',
  ]
  const rows = incidents.map((i) => [
    i.incident_code,
    `"${(i.title || '').replace(/"/g, '""')}"`,
    CATEGORY_META[i.category]?.label || i.category,
    i.severity,
    i.status,
    `${Math.round((i.confidence || 0) * 100)}%`,
    i.data_source,
    i.is_demo ? 'Yes (Demo)' : 'No',
    `"${(i.location_name || '').replace(/"/g, '""')}"`,
    i.latitude,
    i.longitude,
    i.detected_at,
    `"${(i.assigned_unit || '').replace(/"/g, '""')}"`,
  ])
  const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n')
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}
