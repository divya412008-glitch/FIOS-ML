import React, { useEffect, useState } from 'react'
import { HeartPulse } from 'lucide-react'
import { AnalysisWorkspace } from '../components/ui/AnalysisWorkspace'
import { DataSourceBadge, SeverityBadge, StatusBadge } from '../components/ui/Badges'
import { IncidentDetailModal } from '../components/ui/IncidentDetailModal'
import { api } from '../services/api'
import { formatCoords, formatDateTime } from '../utils/formatters'

export function AnimalInjuryPage() {
  const [species, setSpecies] = useState('')
  const [injuryNotes, setInjuryNotes] = useState('')
  const [cases, setCases] = useState([])
  const [selected, setSelected] = useState(null)

  const loadCases = () => {
    api
      .getIncidents({ category: 'injured_animal' })
      .then(setCases)
      .catch(() => {})
  }

  useEffect(() => {
    loadCases()
  }, [])

  return (
    <div className="w-full max-w-full min-w-0 space-y-8">
      <AnalysisWorkspace
        title="Injured Wildlife & Veterinary Triage"
        subtitle="Log camera-trap or field-staff sightings of injured animals requiring rapid veterinary assistance."
        bannerTitle="Important Technical Note on Injury Detection"
        bannerMessage="Satellite imagery cannot detect individual injured animals. Visible injury triage uses camera-trap frames and field staff reports; automated injury classification (YOLO + MobileNetV3) depends on veterinary dataset availability in Phase 4."
        primaryLabel="Upload Camera-Trap / Field Injury Photo"
        endpointFn={api.analyzeWildlife}
        defaultCoords={{
          lat: 10.4012,
          lng: 76.784,
          location: 'Karimala Waterhole Cam 11, Parambikulam',
        }}
        extraFields={
          <div className="space-y-3">
            <div>
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Animal Species
              </label>
              <input
                type="text"
                value={species}
                onChange={(e) => setSpecies(e.target.value)}
                placeholder="e.g., Sambar Deer, Indian Gaur, Leopard"
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#344B36]"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Visible Injury Details
              </label>
              <input
                type="text"
                value={injuryNotes}
                onChange={(e) => setInjuryNotes(e.target.value)}
                placeholder="e.g., Limping on left forelimb, snare wound..."
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#344B36]"
              />
            </div>
          </div>
        }
        buildFormDataExtra={(fd) => {
          fd.append('focus', 'injured_animal')
          fd.append('species', species)
          fd.append('injury_notes', injuryNotes)
        }}
        onIncidentCreated={() => {
          loadCases()
          window.dispatchEvent(new Event('forestvigil:incidents-updated'))
        }}
      />

      <div className="bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-4 sm:p-6 shadow-card">
        <div className="flex items-center gap-2.5 mb-4">
          <HeartPulse className="w-5 h-5 text-[#795B45] shrink-0" />
          <h2 className="text-lg font-bold text-[#344B36]">Active Veterinary Triage Queue</h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {cases.length === 0 ? (
            <div className="md:col-span-2 rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-6 text-center text-xs text-[#795B45]">
              No injured wildlife triage incidents logged yet. Submit a photo report above or log a manual field report in Wildlife Monitoring.
            </div>
          ) : (
            cases.map((c) => (
            <div
              key={c.id}
              onClick={() => setSelected(c)}
              className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] hover:border-[#344B36] p-4 cursor-pointer transition space-y-2.5 min-w-0"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-mono font-bold text-[#795B45]">
                  {c.incident_code}
                </span>
                <SeverityBadge severity={c.severity} />
                <StatusBadge status={c.status} />
                <DataSourceBadge isDemo={c.is_demo} dataSource={c.data_source} />
              </div>
              <p className="font-bold text-[#344B36] break-words">{c.title}</p>
              <p className="text-xs text-[#344B36]/80 break-words">{c.ai_summary || c.description}</p>
              <div className="flex flex-wrap justify-between gap-1.5 text-[11px] text-[#795B45] pt-1">
                <span>{formatCoords(c.latitude, c.longitude)}</span>
                <span>{formatDateTime(c.detected_at)}</span>
              </div>
            </div>
            ))
          )}
        </div>
      </div>

      <IncidentDetailModal
        incident={selected}
        onClose={() => setSelected(null)}
        onUpdated={(upd) => {
          setSelected(upd)
          loadCases()
          window.dispatchEvent(new Event('forestvigil:incidents-updated'))
        }}
      />
    </div>
  )
}
