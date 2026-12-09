import React, { useEffect, useState } from 'react'
import { Layers, MapPin, RefreshCw } from 'lucide-react'
import { ForestMap } from '../components/map/ForestMap'
import {
  CategoryBadge,
  DataSourceBadge,
  StatusBadge,
} from '../components/ui/Badges'
import { IncidentDetailModal } from '../components/ui/IncidentDetailModal'
import { useLiveUpdates } from '../hooks/useLiveUpdates'
import { api } from '../services/api'
import { CATEGORY_META, formatCoords, formatDateTime } from '../utils/formatters'

export function MapPage() {
  const [incidents, setIncidents] = useState([])
  const [sectors, setSectors] = useState([])
  const [traps, setTraps] = useState([])
  const [hotspots, setHotspots] = useState([])
  const [firmsMeta, setFirmsMeta] = useState(null)
  const [refreshing, setRefreshing] = useState(false)

  const [categoryFilter, setCategoryFilter] = useState('all')
  const [statusFilter, setStatusFilter] = useState('all')
  const [basemap, setBasemap] = useState('osm')
  const [showSectors, setShowSectors] = useState(true)
  const [showTraps, setShowTraps] = useState(true)
  const [showHotspots, setShowHotspots] = useState(true)
  const [selectedIncident, setSelectedIncident] = useState(null)

  const loadMapData = async () => {
    setRefreshing(true)
    try {
      const [incRes, secRes, trapRes, firmsRes] = await Promise.all([
        api.getIncidents({ category: categoryFilter, status: statusFilter }),
        api.getSectors(),
        api.getCameraTraps(),
        api.getFirmsHotspots(),
      ])
      setIncidents(incRes)
      setSectors(secRes)
      setTraps(trapRes)
      setHotspots(firmsRes?.hotspots || [])
      setFirmsMeta(firmsRes)
    } finally {
      setRefreshing(false)
    }
  }

  useEffect(() => {
    loadMapData().catch(() => {})
  }, [categoryFilter, statusFilter])

  useLiveUpdates(() => {
    loadMapData().catch(() => {})
  }, 30000)

  return (
    <div className="w-full max-w-full min-w-0 space-y-6 animate-fade-up">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-[#344B36] font-display">
            Interactive Forest Surveillance Map
          </h1>
          <p className="text-sm text-[#795B45] mt-1">
            Georeferenced incidents, forest sectors, camera-trap stations, and NASA FIRMS hotspots.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
          >
            <option value="all">All Categories</option>
            {Object.entries(CATEGORY_META).map(([k, m]) => (
              <option key={k} value={k}>
                {m.label}
              </option>
            ))}
          </select>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
          >
            <option value="all">All Statuses</option>
            <option value="pending">Pending</option>
            <option value="verified">Verified</option>
            <option value="responding">Responding</option>
            <option value="resolved">Resolved</option>
          </select>

          <button
            onClick={() => setBasemap(basemap === 'osm' ? 'satellite' : 'osm')}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#344B36] text-[#F7F5EC] text-xs font-semibold hover:bg-[#253727] transition"
          >
            <Layers className="w-3.5 h-3.5" />
            {basemap === 'osm' ? 'Switch to Satellite Tiles' : 'Switch to OpenStreetMap'}
          </button>
        </div>
      </div>

      {/* Layer Toggles */}
      <div className="flex flex-wrap items-center gap-4 bg-white/85 border border-[#A7BE9A]/60 rounded-2xl px-4 py-3 text-xs font-semibold text-[#344B36]">
        <label className="inline-flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={showSectors}
            onChange={(e) => setShowSectors(e.target.checked)}
            className="accent-[#344B36]"
          />
          Forest Sectors ({sectors.length})
        </label>
        <label className="inline-flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={showTraps}
            onChange={(e) => setShowTraps(e.target.checked)}
            className="accent-[#795B45]"
          />
          Camera Traps ({traps.length})
        </label>
        <label className="inline-flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={showHotspots}
            onChange={(e) => setShowHotspots(e.target.checked)}
            className="accent-[#795B45]"
          />
          Near-Real-Time FIRMS Hotspots ({hotspots.length})
        </label>
        <div className="ml-auto flex items-center gap-3 text-[11px] text-[#77796F]">
          <span>
            {firmsMeta?.status === 'api_key_missing'
              ? 'FIRMS API Key Missing'
              : firmsMeta?.last_successful_sync
                ? `Last FIRMS Sync: ${formatDateTime(firmsMeta.last_successful_sync)}`
                : 'FIRMS Not Synced'}
          </span>
          <button
            onClick={() => loadMapData().catch(() => {})}
            disabled={refreshing}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#DCE9D5] text-[#344B36] hover:bg-[#c7ddc0] transition"
          >
            <RefreshCw className={`w-3 h-3 ${refreshing ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 min-w-0">
        <div className="xl:col-span-8 min-w-0">
          <ForestMap
            incidents={incidents}
            sectors={sectors}
            cameraTraps={traps}
            hotspots={hotspots}
            showSectors={showSectors}
            showCameraTraps={showTraps}
            showHotspots={showHotspots}
            basemap={basemap}
            heightClass="h-[340px] sm:h-[460px] lg:h-[560px]"
            onSelectIncident={setSelectedIncident}
          />
        </div>

        <div className="xl:col-span-4 min-w-0 bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-5 shadow-card flex flex-col max-h-[560px]">
          <h2 className="text-base font-bold text-[#344B36] mb-3 flex items-center gap-2">
            <MapPin className="w-4 h-4 text-[#795B45]" />
            Mapped Incidents ({incidents.length})
          </h2>
          <div className="flex-1 overflow-y-auto space-y-3 pr-1">
            {incidents.map((inc) => (
              <div
                key={inc.id}
                onClick={() => setSelectedIncident(inc)}
                className="p-3.5 rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] hover:border-[#344B36] cursor-pointer transition space-y-1.5"
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <CategoryBadge category={inc.category} />
                  <StatusBadge status={inc.status} />
                  <DataSourceBadge isDemo={inc.is_demo} dataSource={inc.data_source} />
                </div>
                <p className="text-sm font-bold text-[#344B36]">{inc.title}</p>
                <p className="text-[11px] text-[#795B45]">
                  {inc.location_name} • {formatCoords(inc.latitude, inc.longitude)}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>

      <IncidentDetailModal
        incident={selectedIncident}
        onClose={() => setSelectedIncident(null)}
        onUpdated={(upd) => {
          setSelectedIncident(upd)
          loadMapData()
          window.dispatchEvent(new Event('forestvigil:incidents-updated'))
        }}
      />
    </div>
  )
}
