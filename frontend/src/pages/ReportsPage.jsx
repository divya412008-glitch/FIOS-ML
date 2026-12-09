import React, { useEffect, useState } from 'react'
import { Download, Printer } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../services/api'
import { exportIncidentsCsv } from '../utils/formatters'

const PIE_COLORS = ['#344B36', '#A7BE9A', '#795B45', '#DCE9D5', '#F5D8C9']

export function ReportsPage() {
  const [summary, setSummary] = useState(null)
  const [incidents, setIncidents] = useState([])

  useEffect(() => {
    Promise.all([api.getSummary(), api.getIncidents()])
      .then(([s, i]) => {
        setSummary(s)
        setIncidents(i)
      })
      .catch(() => {})
  }, [])

  const statusData = Object.entries(summary?.by_status || {}).map(([name, value]) => ({
    name,
    value,
  }))

  const sectorData = summary?.sector_stats || []

  return (
    <div className="w-full max-w-full min-w-0 space-y-6 animate-fade-up">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl sm:text-3xl font-bold text-[#344B36] font-display">
            Reports &amp; Research Analytics
          </h1>
          <p className="text-sm text-[#795B45] mt-1">
            Incident breakdown by forest sector, verification performance, and ML evaluation roadmap.
          </p>
        </div>

        <div className="flex flex-wrap gap-2 shrink-0">
          <button
            onClick={() => exportIncidentsCsv(incidents, 'forestvigil_analytics_report.csv')}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#344B36] text-[#F7F5EC] text-xs font-semibold hover:bg-[#253727] transition"
          >
            <Download className="w-4 h-4" /> Export CSV
          </button>
          <button
            onClick={() => window.print()}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#DCE9D5] text-[#344B36] text-xs font-semibold hover:bg-[#cbe0c0] transition"
          >
            <Printer className="w-4 h-4" /> Print Report
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 min-w-0">
        <div className="lg:col-span-7 min-w-0 bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-5 sm:p-6 shadow-card">
          <h2 className="text-lg font-bold text-[#344B36]">Incidents by Forest Sector</h2>
          <p className="text-xs text-[#795B45] mb-4">Total vs Pending Review across monitored ranges</p>
          <div className="h-64 w-full min-w-0">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sectorData} margin={{ top: 6, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#DCE9D5" />
                <XAxis dataKey="code" tick={{ fill: '#795B45', fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fill: '#795B45', fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#F7F5EC',
                    borderColor: '#A7BE9A',
                    borderRadius: '12px',
                  }}
                />
                <Bar dataKey="incident_count" name="Total" fill="#344B36" radius={[6, 6, 0, 0]} />
                <Bar dataKey="pending_count" name="Pending" fill="#795B45" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="lg:col-span-5 min-w-0 bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-5 sm:p-6 shadow-card">
          <h2 className="text-lg font-bold text-[#344B36]">Alert Lifecycle Status</h2>
          <p className="text-xs text-[#795B45] mb-4">Officer verification distribution</p>
          <div className="h-64 w-full min-w-0">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={statusData}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  outerRadius={85}
                  label
                >
                  {statusData.map((_, idx) => (
                    <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Research Evaluation Roadmap Table */}
      <div className="bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-5 sm:p-6 shadow-card min-w-0">
        <h2 className="text-lg font-bold text-[#344B36]">
          AI/ML Model Integration &amp; Evaluation Matrix
        </h2>
        <p className="text-xs text-[#795B45] mb-4">
          Current Phase 1 computer-vision baselines vs upcoming Phase 3 &amp; Phase 4 deep learning research models.
        </p>

        <div className="w-full max-w-full overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-[#DCE9D5] text-[11px] font-bold uppercase text-[#795B45]">
                <th className="py-3 pr-4">Detection Task</th>
                <th className="py-3 pr-4">Active Phase 1 Engine</th>
                <th className="py-3 pr-4">Planned Research Model</th>
                <th className="py-3">Evaluation Metrics</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#DCE9D5]/60">
              {(summary?.evaluation_roadmap || []).map((row) => (
                <tr key={row.task}>
                  <td className="py-3 pr-4 font-semibold text-[#344B36]">{row.task}</td>
                  <td className="py-3 pr-4 text-xs text-[#795B45]">{row.current_engine}</td>
                  <td className="py-3 pr-4 text-xs font-semibold text-[#344B36]">
                    {row.planned_model}
                  </td>
                  <td className="py-3 text-xs text-[#344B36]/80">{row.target_metrics}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
