import React, { useEffect, useState } from 'react'
import { CheckCircle2, Clock, MapPin, ShieldAlert, X, XCircle } from 'lucide-react'
import {
  formatCoords,
  formatDateTime,
  parseMetadata,
} from '../../utils/formatters'
import {
  CategoryBadge,
  DataSourceBadge,
  SeverityBadge,
  StatusBadge,
} from './Badges'
import { api } from '../../services/api'
import { ProtectedImage } from './ProtectedImage'

export function IncidentDetailModal({ incident, onClose, onUpdated }) {
  const [notes, setNotes] = useState('')
  const [unit, setUnit] = useState(incident?.assigned_unit || '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setUnit(incident?.assigned_unit || '')
    setNotes('')
    setError('')
  }, [incident?.id, incident?.assigned_unit, incident?.verification_notes])

  if (!incident) return null
  const meta = parseMetadata(incident.metadata_json)

  const handleStatusChange = async (newStatus) => {
    setSaving(true)
    setError('')
    try {
      const updated = await api.updateIncidentStatus(incident.id, {
        status: newStatus,
        verification_notes: notes.trim(),
        assigned_unit: unit,
      })
      onUpdated?.(updated)
      setNotes('')
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-[#253727]/55 backdrop-blur-sm flex items-center justify-center p-2.5 sm:p-4">
      <div className="bg-[#F7F5EC] border border-[#A7BE9A] rounded-2xl sm:rounded-3xl max-w-4xl w-full max-h-[92vh] sm:max-h-[90vh] overflow-y-auto shadow-2xl animate-fade-up">
        <div className="sticky top-0 z-10 bg-[#F7F5EC]/95 backdrop-blur border-b border-[#DCE9D5] px-4 sm:px-6 py-3.5 sm:py-4 flex items-start justify-between gap-3 sm:gap-4">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2 mb-1.5">
              <span className="text-xs font-mono font-semibold text-[#795B45] bg-[#DCE9D5] px-2 py-0.5 rounded-md">
                {incident.incident_code}
              </span>
              <CategoryBadge category={incident.category} />
              <SeverityBadge severity={incident.severity} />
              <StatusBadge status={incident.status} />
              <DataSourceBadge isDemo={incident.is_demo} dataSource={incident.data_source} />
            </div>
            <h3 className="text-lg sm:text-xl font-bold text-[#344B36] font-display break-words">
              {incident.title}
            </h3>
          </div>
          <button
            onClick={onClose}
            className="shrink-0 min-h-[40px] min-w-[40px] flex items-center justify-center p-2 rounded-xl hover:bg-[#DCE9D5] text-[#344B36] transition"
            aria-label="Close modal"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-4 sm:p-6 space-y-4 sm:space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-white rounded-2xl p-3 border border-[#A7BE9A]/50">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#795B45] mb-2">
                Primary / Original Capture
              </p>
              {incident.image_url ? (
                <ProtectedImage
                  src={incident.image_url}
                  alt={incident.title}
                  className="w-full h-56 object-cover rounded-xl border border-[#DCE9D5]"
                />
              ) : (
                <div className="w-full h-56 rounded-xl bg-[#DCE9D5]/40 flex items-center justify-center text-sm text-[#795B45]">
                  No image attached
                </div>
              )}
            </div>

            <div className="bg-white rounded-2xl p-3 border border-[#A7BE9A]/50">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#795B45] mb-2">
                Analysis / Annotated View
              </p>
              {incident.annotated_image_url ? (
                <ProtectedImage
                  src={incident.annotated_image_url}
                  alt="Annotated analysis"
                  className="w-full h-56 object-cover rounded-xl border border-[#DCE9D5]"
                />
              ) : (
                <div className="w-full h-56 rounded-xl bg-[#DCE9D5]/40 flex items-center justify-center text-sm text-[#795B45]">
                  No annotated view
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 bg-white rounded-2xl p-4 border border-[#A7BE9A]/50 text-sm">
            <div className="min-w-0">
              <p className="text-xs font-semibold text-[#795B45] uppercase">Location &amp; Coordinates</p>
              <p className="font-semibold text-[#344B36] mt-1 flex items-start gap-1.5 break-words">
                <MapPin className="w-4 h-4 text-[#795B45] shrink-0 mt-0.5" />
                <span className="min-w-0">{incident.location_name}</span>
              </p>
              <p className="text-xs text-[#344B36]/75 mt-0.5">
                {formatCoords(incident.latitude, incident.longitude)}
              </p>
            </div>
            <div className="min-w-0">
              <p className="text-xs font-semibold text-[#795B45] uppercase">Detected Timestamp</p>
              <p className="font-semibold text-[#344B36] mt-1 flex items-start gap-1.5 break-words">
                <Clock className="w-4 h-4 text-[#795B45] shrink-0 mt-0.5" />
                <span className="min-w-0">{formatDateTime(incident.detected_at)}</span>
              </p>
              <p className="text-xs text-[#344B36]/75 mt-0.5 break-words">
                Method: {incident.analysis_method}
              </p>
            </div>
            <div className="min-w-0">
              <p className="text-xs font-semibold text-[#795B45] uppercase">Confidence &amp; Priority</p>
              <p className="text-lg font-bold text-[#344B36] mt-1">
                {incident.confidence != null ? `${Math.round(incident.confidence * 100)}%` : 'N/A'}
              </p>
              <p className="text-xs text-[#344B36]/75">
                {incident.confidence != null ? 'Officer confirmation required' : 'Manual / no model score'}
              </p>
            </div>
          </div>

          <div className="bg-white rounded-2xl p-4 border border-[#A7BE9A]/50 space-y-2">
            <p className="text-xs font-semibold uppercase text-[#795B45]">Analysis Summary</p>
            <p className="text-sm text-[#344B36] break-words">{incident.ai_summary || incident.description}</p>
            {Object.keys(meta).length > 0 && (
              <div className="pt-2 flex flex-wrap gap-2">
                {Object.entries(meta).map(([k, v]) => (
                  <span
                    key={k}
                    className="text-xs bg-[#F7F5EC] border border-[#DCE9D5] px-2.5 py-1 rounded-lg text-[#344B36] break-words max-w-full"
                  >
                    <strong className="text-[#795B45]">{k}:</strong> {String(v)}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="bg-[#DCE9D5]/45 rounded-2xl p-4 sm:p-5 border border-[#A7BE9A] space-y-4">
            <h4 className="font-semibold text-[#344B36] flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-[#795B45]" />
              Officer Verification & Dispatch Action
            </h4>
            {error && (
              <p className="text-xs text-[#7E2B19] bg-[#F5D8C9] px-3 py-2 rounded-lg">
                {error}
              </p>
            )}
            <div className="bg-white/85 rounded-xl px-3.5 py-2.5 border border-[#A7BE9A]/70">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#795B45]">
                Latest Saved Verification Note
              </p>
              <p className="text-xs text-[#344B36] mt-1 whitespace-pre-wrap">
                {incident.verification_notes?.trim()
                  ? incident.verification_notes
                  : 'No verification note saved yet.'}
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-[#344B36] mb-1">
                  Assigned Response Unit
                </label>
                <input
                  type="text"
                  value={unit}
                  onChange={(e) => setUnit(e.target.value)}
                  placeholder="e.g., Nilambur Rapid Squad B"
                  className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#344B36]"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#344B36] mb-1">
                  New Verification / Field Note
                </label>
                <input
                  type="text"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Enter ground verification observations..."
                  className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#344B36]"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:flex sm:flex-wrap gap-2.5">
              <button
                disabled={saving}
                onClick={() => handleStatusChange('verified')}
                className="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 min-h-[44px] rounded-xl text-sm font-semibold bg-[#344B36] text-[#F7F5EC] hover:bg-[#253727] disabled:opacity-50 transition"
              >
                <CheckCircle2 className="w-4 h-4 shrink-0" /> Verify Incident
              </button>
              <button
                disabled={saving}
                onClick={() => handleStatusChange('responding')}
                className="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 min-h-[44px] rounded-xl text-sm font-semibold bg-[#A7BE9A] text-[#253727] hover:bg-[#93ad84] disabled:opacity-50 transition"
              >
                Dispatch / Responding
              </button>
              <button
                disabled={saving}
                onClick={() => handleStatusChange('resolved')}
                className="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 min-h-[44px] rounded-xl text-sm font-semibold bg-white border border-[#A7BE9A] text-[#344B36] hover:bg-[#DCE9D5] disabled:opacity-50 transition"
              >
                Mark Resolved
              </button>
              <button
                disabled={saving}
                onClick={() => handleStatusChange('rejected')}
                className="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 min-h-[44px] rounded-xl text-sm font-semibold bg-[#F5D8C9] text-[#795B45] hover:bg-[#ecc5b2] disabled:opacity-50 transition"
              >
                <XCircle className="w-4 h-4 shrink-0" /> Reject / False Alarm
              </button>
            </div>
          </div>

          {incident.action_logs?.length > 0 && (
            <div className="bg-white rounded-2xl p-4 border border-[#A7BE9A]/50">
              <p className="text-xs font-semibold uppercase text-[#795B45] mb-3">
                Incident Verification Audit Trail
              </p>
              <div className="space-y-2.5">
                {incident.action_logs.map((log) => (
                  <div
                    key={log.id}
                    className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 text-xs border-l-2 border-[#A7BE9A] pl-3 py-1"
                  >
                    <div className="min-w-0 break-words">
                      <span className="font-semibold text-[#344B36]">{log.actor_name}</span>{' '}
                      <span className="text-[#795B45]">
                        set status to <strong>{log.new_status}</strong>
                      </span>
                      {log.note && <p className="text-[#344B36]/80 mt-0.5 break-words">{log.note}</p>}
                    </div>
                    <span className="text-[#795B45]/80 shrink-0">
                      {formatDateTime(log.created_at)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
