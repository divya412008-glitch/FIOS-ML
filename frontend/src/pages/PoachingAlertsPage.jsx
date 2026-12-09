import React, { useEffect, useState } from 'react'
import { ShieldAlert } from 'lucide-react'
import { AnalysisWorkspace } from '../components/ui/AnalysisWorkspace'
import { DataSourceBadge, SeverityBadge, StatusBadge } from '../components/ui/Badges'
import { IncidentDetailModal } from '../components/ui/IncidentDetailModal'
import { api } from '../services/api'
import { formatCoords, formatDateTime } from '../utils/formatters'

export function PoachingAlertsPage() {
  const [sensorType, setSensorType] = useState('Camera-Trap + Acoustic PIR')
  const [alerts, setAlerts] = useState([])
  const [selected, setSelected] = useState(null)

  const [manualTitle, setManualTitle] = useState('')
  const [manualLocation, setManualLocation] = useState('Karulai Ridge Trail Cam 07')
  const [manualLat, setManualLat] = useState('11.2810')
  const [manualLng, setManualLng] = useState('76.2389')
  const [manualNotes, setManualNotes] = useState('')
  const [submittingManual, setSubmittingManual] = useState(false)

  const loadAlerts = () => {
    api
      .getIncidents({ category: 'poaching_alert' })
      .then(setAlerts)
      .catch(() => {})
  }

  useEffect(() => {
    loadAlerts()
  }, [])

  const submitManualReport = async (e) => {
    e.preventDefault()
    if (!manualTitle.trim()) return
    setSubmittingManual(true)
    try {
      await api.createIncident({
        title: manualTitle.trim(),
        category: 'poaching_alert',
        severity: 'critical',
        data_source: 'manual_field_report',
        analysis_method: 'sensor_and_patrol_report',
        is_demo: false,
        confidence: null,
        latitude: Number(manualLat),
        longitude: Number(manualLng),
        location_name: manualLocation,
        description: manualNotes || 'Acoustic/perimeter intrusion report submitted by officer.',
        ai_summary: `Field / sensor trigger (${sensorType}) logged for rapid patrol verification.`,
      })
      setManualTitle('')
      setManualNotes('')
      loadAlerts()
      window.dispatchEvent(new Event('forestvigil:incidents-updated'))
    } finally {
      setSubmittingManual(false)
    }
  }

  return (
    <div className="w-full max-w-full min-w-0 space-y-8">
      <AnalysisWorkspace
        title="Hunting & Poaching Intrusion Alerts"
        subtitle="Combine camera-trap imagery, acoustic/PIR perimeter sensors, and field reports to surface poaching risks."
        bannerTitle="Multi-Source Anti-Poaching Workflow"
        bannerMessage="Satellite imagery cannot confirm poaching activity. This module combines camera-trap uploads, acoustic/motion sensor triggers, and ranger reports for rapid patrol verification."
        primaryLabel="Upload Suspicious Camera-Trap Capture"
        endpointFn={api.analyzeWildlife}
        defaultCoords={{
          lat: 11.281,
          lng: 76.2389,
          location: 'Karulai Ridge Trail Cam 07, Nilambur',
        }}
        extraFields={
          <div>
            <label className="block text-xs font-semibold text-[#344B36] mb-1">
              Trigger Sensor Source
            </label>
            <input
              type="text"
              value={sensorType}
              onChange={(e) => setSensorType(e.target.value)}
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#344B36]"
            />
          </div>
        }
        buildFormDataExtra={(fd) => {
          fd.append('focus', 'poaching_alert')
          fd.append('species', sensorType)
        }}
        onIncidentCreated={() => {
          loadAlerts()
          window.dispatchEvent(new Event('forestvigil:incidents-updated'))
        }}
      />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 min-w-0">
        <form
          onSubmit={submitManualReport}
          className="lg:col-span-5 min-w-0 bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-4 sm:p-6 shadow-card space-y-3"
        >
          <h2 className="text-lg font-bold text-[#344B36] flex items-center gap-2">
            <ShieldAlert className="w-5 h-5 text-[#795B45] shrink-0" />
            Log Acoustic / Patrol Poaching Report
          </h2>
          <p className="text-xs text-[#795B45]">
            Use this form when an acoustic gunshot/chainsaw sensor or beat officer reports suspicious intrusion without an image file.
          </p>
          <input
            required
            type="text"
            value={manualTitle}
            onChange={(e) => setManualTitle(e.target.value)}
            placeholder="Incident title (e.g., Night vehicle movement on restricted track)"
            className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm"
          />
          <input
            required
            type="text"
            value={manualLocation}
            onChange={(e) => setManualLocation(e.target.value)}
            placeholder="Location / Beat"
            className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm"
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              type="number"
              step="0.0001"
              value={manualLat}
              onChange={(e) => setManualLat(e.target.value)}
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm"
            />
            <input
              type="number"
              step="0.0001"
              value={manualLng}
              onChange={(e) => setManualLng(e.target.value)}
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm"
            />
          </div>
          <textarea
            rows={2}
            value={manualNotes}
            onChange={(e) => setManualNotes(e.target.value)}
            placeholder="Sensor decibel spike, snare evidence, or patrol notes..."
            className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={submittingManual}
            className="w-full py-2.5 min-h-[44px] rounded-xl bg-[#795B45] hover:bg-[#614836] text-[#F7F5EC] text-sm font-semibold transition"
          >
            {submittingManual ? 'Submitting...' : 'Submit Critical Poaching Alert'}
          </button>
        </form>

        <div className="lg:col-span-7 min-w-0 bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-4 sm:p-6 shadow-card space-y-3">
          <h2 className="text-lg font-bold text-[#344B36]">Poaching &amp; Intrusion Feed</h2>
          <div className="space-y-3">
            {alerts.map((a) => (
              <div
                key={a.id}
                onClick={() => setSelected(a)}
                className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] hover:border-[#344B36] p-4 cursor-pointer transition space-y-2"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-mono font-bold text-[#795B45]">
                    {a.incident_code}
                  </span>
                  <SeverityBadge severity={a.severity} />
                  <StatusBadge status={a.status} />
                  <DataSourceBadge isDemo={a.is_demo} dataSource={a.data_source} />
                </div>
                <p className="font-bold text-[#344B36] break-words">{a.title}</p>
                <p className="text-xs text-[#344B36]/80 break-words">{a.ai_summary || a.description}</p>
                <div className="flex flex-wrap justify-between gap-1.5 text-[11px] text-[#795B45]">
                  <span>{formatCoords(a.latitude, a.longitude)}</span>
                  <span>{formatDateTime(a.detected_at)}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <IncidentDetailModal
        incident={selected}
        onClose={() => setSelected(null)}
        onUpdated={(upd) => {
          setSelected(upd)
          loadAlerts()
          window.dispatchEvent(new Event('forestvigil:incidents-updated'))
        }}
      />
    </div>
  )
}
