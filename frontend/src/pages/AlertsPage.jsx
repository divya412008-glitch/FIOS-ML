import React, { useEffect, useState } from 'react'
import { BellRing, CheckCircle2, Search, XCircle } from 'lucide-react'
import {
  CategoryBadge,
  DataSourceBadge,
  SeverityBadge,
  StatusBadge,
} from '../components/ui/Badges'
import { IncidentDetailModal } from '../components/ui/IncidentDetailModal'
import { ProtectedImage } from '../components/ui/ProtectedImage'
import { api } from '../services/api'
import { CATEGORY_META, formatCoords, formatDateTime } from '../utils/formatters'

export function AlertsPage() {
  const [incidents, setIncidents] = useState([])
  const [statusFilter, setStatusFilter] = useState('pending')
  const [categoryFilter, setCategoryFilter] = useState('all')
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState(null)
  const [actionError, setActionError] = useState('')

  const loadAlerts = () => {
    api
      .getIncidents({
        status: statusFilter,
        category: categoryFilter,
        search,
      })
      .then(setIncidents)
      .catch((err) => setActionError(err.message || 'Could not load alerts.'))
  }

  useEffect(() => {
    loadAlerts()
  }, [statusFilter, categoryFilter, search])

  const quickUpdate = async (e, inc, status) => {
    e.stopPropagation()
    setActionError('')
    try {
      await api.updateIncidentStatus(inc.id, {
        status,
        verification_notes: `Quick triage update to ${status}.`,
      })
      loadAlerts()
      window.dispatchEvent(new Event('forestvigil:incidents-updated'))
    } catch (err) {
      setActionError(err.message || 'Status update failed.')
    }
  }

  return (
    <div className="w-full max-w-full min-w-0 space-y-6 animate-fade-up">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl sm:text-3xl font-bold text-[#344B36] font-display">
            Emergency Alert Management
          </h1>
          <p className="text-sm text-[#795B45] mt-1">
            Verify automated and field-submitted incidents, dispatch response teams, or reject false alarms.
          </p>
        </div>
      </div>

      <div className="bg-white/90 border border-[#A7BE9A]/60 rounded-2xl p-4 flex flex-wrap items-center gap-3 shadow-card min-w-0">
        <div className="flex flex-wrap gap-1.5 bg-[#F7F5EC] p-1 rounded-xl border border-[#DCE9D5] w-full sm:w-auto">
          {[
            { key: 'pending', label: 'Pending' },
            { key: 'verified', label: 'Verified' },
            { key: 'responding', label: 'Responding' },
            { key: 'all', label: 'All Active & Past' },
          ].map((tab) => (
            <button
              key={tab.key}
              onClick={() => setStatusFilter(tab.key)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                statusFilter === tab.key
                  ? 'bg-[#344B36] text-[#F7F5EC]'
                  : 'text-[#795B45] hover:text-[#344B36]'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="w-full sm:w-auto min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
        >
          <option value="all">All Categories</option>
          {Object.entries(CATEGORY_META).map(([k, m]) => (
            <option key={k} value={k}>
              {m.label}
            </option>
          ))}
        </select>

        <div className="relative w-full sm:flex-1 min-w-0 sm:min-w-[200px]">
          <Search className="w-4 h-4 text-[#795B45] absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search alert title, code, or location..."
            className="w-full min-w-0 rounded-xl border border-[#A7BE9A] bg-white pl-9 pr-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-[#344B36]"
          />
        </div>
      </div>

      <div className="space-y-4">
        {actionError && (
          <div className="rounded-2xl bg-[#F5D8C9] border border-[#795B45]/30 px-4 py-3 text-xs font-semibold text-[#7E2B19]">
            {actionError}
          </div>
        )}
        {incidents.map((inc) => (
          <div
            key={inc.id}
            onClick={() => setSelected(inc)}
            className="bg-white/95 border border-[#A7BE9A]/60 hover:border-[#344B36] rounded-3xl p-4 sm:p-5 shadow-card cursor-pointer transition flex flex-col lg:flex-row gap-4 sm:gap-5 min-w-0"
          >
            {inc.image_url && (
              <ProtectedImage
                src={inc.annotated_image_url || inc.image_url}
                alt={inc.title}
                className="w-full lg:w-48 h-40 lg:h-36 object-cover rounded-2xl border border-[#DCE9D5] shrink-0"
              />
            )}

            <div className="flex-1 min-w-0 space-y-2.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-mono font-bold text-[#795B45] bg-[#DCE9D5] px-2 py-0.5 rounded-md">
                  {inc.incident_code}
                </span>
                <CategoryBadge category={inc.category} />
                <SeverityBadge severity={inc.severity} />
                <StatusBadge status={inc.status} />
                <DataSourceBadge isDemo={inc.is_demo} dataSource={inc.data_source} />
              </div>

              <h3 className="text-base sm:text-lg font-bold text-[#344B36] break-words">{inc.title}</h3>
              <p className="text-xs text-[#344B36]/85 break-words">
                {inc.ai_summary || inc.description}
              </p>

              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#795B45]">
                <span>
                  Location: <strong className="text-[#344B36]">{inc.location_name}</strong> (
                  {formatCoords(inc.latitude, inc.longitude)})
                </span>
                <span>
                  Confidence:{' '}
                  <strong className="text-[#344B36]">
                    {inc.confidence != null ? `${Math.round(inc.confidence * 100)}%` : 'Unavailable'}
                  </strong>
                </span>
                <span>Detected: {formatDateTime(inc.detected_at)}</span>
              </div>
            </div>

            <div className="flex flex-wrap lg:flex-col justify-end gap-2 shrink-0">
              {inc.status === 'pending' && (
                <>
                  <button
                    onClick={(e) => quickUpdate(e, inc, 'verified')}
                    className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#344B36] text-[#F7F5EC] text-xs font-semibold hover:bg-[#253727] transition"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" /> Verify
                  </button>
                  <button
                    onClick={(e) => quickUpdate(e, inc, 'rejected')}
                    className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#F5D8C9] text-[#795B45] text-xs font-semibold hover:bg-[#ebc3ae] transition"
                  >
                    <XCircle className="w-3.5 h-3.5" /> Reject
                  </button>
                </>
              )}
              {inc.status === 'verified' && (
                <button
                  onClick={(e) => quickUpdate(e, inc, 'responding')}
                  className="px-3.5 py-2 rounded-xl bg-[#A7BE9A] text-[#253727] text-xs font-semibold hover:bg-[#95ae87] transition"
                >
                  Dispatch Unit
                </button>
              )}
              {inc.status === 'responding' && (
                <button
                  onClick={(e) => quickUpdate(e, inc, 'resolved')}
                  className="px-3.5 py-2 rounded-xl bg-[#DCE9D5] text-[#344B36] text-xs font-semibold hover:bg-[#c8dec0] transition"
                >
                  Mark Resolved
                </button>
              )}
            </div>
          </div>
        ))}

        {incidents.length === 0 && (
          <div className="bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-12 text-center text-[#795B45]">
            <BellRing className="w-8 h-8 mx-auto mb-2 opacity-70" />
            <p className="font-semibold text-[#344B36]">No alerts match the current filter.</p>
          </div>
        )}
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
