import React, { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Download, History, Search } from 'lucide-react'
import {
  CategoryBadge,
  DataSourceBadge,
  SeverityBadge,
  StatusBadge,
} from '../components/ui/Badges'
import { IncidentDetailModal } from '../components/ui/IncidentDetailModal'
import { api } from '../services/api'
import {
  CATEGORY_META,
  exportIncidentsCsv,
  formatCoords,
  formatDateTime,
} from '../utils/formatters'

export function HistoryPage() {
  const [searchParams] = useSearchParams()
  const [incidents, setIncidents] = useState([])
  const [category, setCategory] = useState('all')
  const [status, setStatus] = useState('all')
  const [demoMode, setDemoMode] = useState('all')
  const [search, setSearch] = useState(() => searchParams.get('q') || '')
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    const q = searchParams.get('q')
    if (q !== null) setSearch(q)
  }, [searchParams])

  const loadHistory = () => {
    const params = { category, status, search }
    if (demoMode === 'demo') params.is_demo = true
    if (demoMode === 'live') params.is_demo = false
    api.getIncidents(params).then(setIncidents).catch(() => {})
  }

  useEffect(() => {
    loadHistory()
  }, [category, status, demoMode, search])

  return (
    <div className="w-full max-w-full min-w-0 space-y-6 animate-fade-up">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl sm:text-3xl font-bold text-[#344B36] font-display">
            Incident History &amp; Audit Ledger
          </h1>
          <p className="text-sm text-[#795B45] mt-1">
            Complete archive of past forest threats, officer verification notes, and response timelines.
          </p>
        </div>
        <button
          onClick={() => exportIncidentsCsv(incidents)}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#344B36] text-[#F7F5EC] text-xs font-semibold hover:bg-[#253727] transition self-start sm:self-auto shrink-0"
        >
          <Download className="w-4 h-4" />
          Export CSV ({incidents.length})
        </button>
      </div>

      <div className="bg-white/90 border border-[#A7BE9A]/60 rounded-2xl p-4 flex flex-wrap items-center gap-3 shadow-card min-w-0">
        <div className="relative w-full sm:flex-1 min-w-0 sm:min-w-[200px]">
          <Search className="w-4 h-4 text-[#795B45] absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by ID, title, or beat name..."
            className="w-full min-w-0 rounded-xl border border-[#A7BE9A] bg-white pl-9 pr-3 py-2 text-xs"
          />
        </div>

        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="w-full sm:w-auto min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
        >
          <option value="all">All Categories</option>
          {Object.entries(CATEGORY_META).map(([k, m]) => (
            <option key={k} value={k}>
              {m.label}
            </option>
          ))}
        </select>

        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="w-full sm:w-auto min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
        >
          <option value="all">All Statuses</option>
          <option value="pending">Pending</option>
          <option value="verified">Verified</option>
          <option value="responding">Responding</option>
          <option value="resolved">Resolved</option>
          <option value="rejected">Rejected</option>
        </select>

        <select
          value={demoMode}
          onChange={(e) => setDemoMode(e.target.value)}
          className="w-full sm:w-auto min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
        >
          <option value="all">Demo + Live Combined</option>
          <option value="live">Uploaded / Live Only</option>
          <option value="demo">Demo Samples Only</option>
        </select>
      </div>

      <div className="bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-4 sm:p-6 shadow-card min-w-0">
        <div className="w-full max-w-full overflow-x-auto">
        <table className="w-full text-left border-collapse text-sm">
          <thead>
            <tr className="border-b border-[#DCE9D5] text-[11px] font-bold uppercase text-[#795B45]">
              <th className="py-3 pr-4">Code &amp; Title</th>
              <th className="py-3 pr-4">Category</th>
              <th className="py-3 pr-4">Data Source</th>
              <th className="py-3 pr-4">Coordinates</th>
              <th className="py-3 pr-4">Severity</th>
              <th className="py-3 pr-4">Status</th>
              <th className="py-3">Detected At</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#DCE9D5]/60">
            {incidents.map((inc) => (
              <tr
                key={inc.id}
                onClick={() => setSelected(inc)}
                className="hover:bg-[#F7F5EC] cursor-pointer transition"
              >
                <td className="py-3.5 pr-4">
                  <p className="font-semibold text-[#344B36]">{inc.title}</p>
                  <p className="text-xs font-mono text-[#795B45]">{inc.incident_code}</p>
                </td>
                <td className="py-3.5 pr-4">
                  <CategoryBadge category={inc.category} />
                </td>
                <td className="py-3.5 pr-4">
                  <DataSourceBadge isDemo={inc.is_demo} dataSource={inc.data_source} />
                </td>
                <td className="py-3.5 pr-4 text-xs text-[#795B45]">
                  {formatCoords(inc.latitude, inc.longitude)}
                </td>
                <td className="py-3.5 pr-4">
                  <SeverityBadge severity={inc.severity} />
                </td>
                <td className="py-3.5 pr-4">
                  <StatusBadge status={inc.status} />
                </td>
                <td className="py-3.5 text-xs text-[#795B45] whitespace-nowrap">
                  {formatDateTime(inc.detected_at)}
                </td>
              </tr>
            ))}
            {incidents.length === 0 && (
              <tr>
                <td colSpan={7} className="py-10 text-center text-[#795B45]">
                  <History className="w-6 h-6 mx-auto mb-2 opacity-60" />
                  No historical incidents found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        </div>
      </div>

      <IncidentDetailModal
        incident={selected}
        onClose={() => setSelected(null)}
        onUpdated={(upd) => {
          setSelected(upd)
          loadHistory()
        }}
      />
    </div>
  )
}
