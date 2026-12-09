import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertCircle,
  AlertTriangle,
  ArrowUpRight,
  BellRing,
  Camera,
  CheckCircle2,
  Cloud,
  Filter,
  Flame,
  HeartPulse,
  Loader2,
  Map as MapIcon,
  Mountain,
  PawPrint,
  RefreshCw,
  RotateCcw,
  Satellite,
  ShieldCheck,
  Trees,
} from 'lucide-react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useLiveUpdates } from '../hooks/useLiveUpdates'
import { api } from '../services/api'
import { ForestMap } from '../components/map/ForestMap'
import { StatCard } from '../components/ui/StatCard'
import { ProtectedImage } from '../components/ui/ProtectedImage'
import {
  CategoryBadge,
  DataSourceBadge,
  ModelNoticeBanner,
  SeverityBadge,
  StatusBadge,
} from '../components/ui/Badges'
import { IncidentDetailModal } from '../components/ui/IncidentDetailModal'
import { formatCoords, formatDateTime } from '../utils/formatters'

const BAR_COLORS = ['#795B45', '#A7BE9A', '#8C6B4F', '#344B36', '#B5896E', '#5B4331']

const DEFAULT_FILTERS = {
  sector_id: '',
  status: 'all',
  severity: 'all',
  date_from: '',
  date_to: '',
  include_demo: false,
}

export function DashboardPage() {
  const navigate = useNavigate()

  const [filters, setFilters] = useState(DEFAULT_FILTERS)
  const [overview, setOverview] = useState(null)
  const [allSectors, setAllSectors] = useState([])
  const [cameraTraps, setCameraTraps] = useState([])
  const [firmsHotspots, setFirmsHotspots] = useState([])

  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [syncingNow, setSyncingNow] = useState(false)
  const [selectedIncident, setSelectedIncident] = useState(null)

  const loadDashboard = useCallback(
    async (activeFilters = filters, silent = false) => {
      if (!silent) {
        setRefreshing(true)
      }
      setError('')
      try {
        const [ovRes, secRes, trapRes, firmsRes] = await Promise.all([
          api.getDashboardOverview({
            sector_id: activeFilters.sector_id || undefined,
            status: activeFilters.status,
            severity: activeFilters.severity,
            date_from: activeFilters.date_from || undefined,
            date_to: activeFilters.date_to || undefined,
            include_demo: activeFilters.include_demo,
          }),
          api.getSectors().catch(() => null),
          api.getCameraTraps().catch(() => null),
          api.getFirmsHotspots().catch(() => null),
        ])
        setOverview(ovRes)
        if (Array.isArray(secRes)) setAllSectors(secRes)
        if (Array.isArray(trapRes)) setCameraTraps(trapRes)
        if (firmsRes?.hotspots) setFirmsHotspots(firmsRes.hotspots)
      } catch (err) {
        setError(err.message || 'Failed to load unified dashboard overview.')
      } finally {
        setLoading(false)
        setRefreshing(false)
      }
    },
    [filters]
  )

  useEffect(() => {
    loadDashboard(filters)
  }, [filters, loadDashboard])

  const { wsConnected } = useLiveUpdates(() => loadDashboard(filters, true), 30000)

  useEffect(() => {
    const onUpdated = () => loadDashboard(filters, true)
    window.addEventListener('forestvigil:incidents-updated', onUpdated)
    return () => window.removeEventListener('forestvigil:incidents-updated', onUpdated)
  }, [filters, loadDashboard])

  const handleSyncNow = async () => {
    setSyncingNow(true)
    setError('')
    try {
      await api.triggerSyncNow('all')
      await loadDashboard(filters)
      window.dispatchEvent(new Event('forestvigil:incidents-updated'))
    } catch (err) {
      setError(err.message || 'Feed synchronization failed.')
    } finally {
      setSyncingNow(false)
    }
  }

  const openIncidentModal = async (inc) => {
    setSelectedIncident(inc)
    try {
      const full = await api.getIncident(inc.id)
      setSelectedIncident(full)
    } catch {
      // keep summary payload if detail fetch fails transiently
    }
  }

  const updateFilter = (key, value) => {
    setFilters((prev) => ({ ...prev, [key]: value }))
  }

  const resetFilters = () => {
    setFilters(DEFAULT_FILTERS)
  }

  const hasActiveFilters =
    Boolean(filters.sector_id) ||
    filters.status !== 'all' ||
    filters.severity !== 'all' ||
    Boolean(filters.date_from) ||
    Boolean(filters.date_to) ||
    filters.include_demo

  const counts = overview?.counts || {}
  const byStatus = counts.by_status || {}
  const bySeverity = counts.by_severity || {}
  const byCategory = counts.by_category || {}
  const demoSummary = overview?.demo_summary || {}
  const modules = overview?.modules || {}
  const recentIncidents = overview?.recent_incidents || []
  const pendingAlerts = overview?.pending_alerts || []
  const sectorSummaries = overview?.sector_summaries || []
  const timeSeries = overview?.time_series || []
  const syncInfo = overview?.sync_and_sources || {}

  const fireMod = modules.forest_fire || {}
  const deforMod = modules.deforestation || {}
  const landMod = modules.landslide || {}
  const wildlifeMod = modules.wildlife || {}
  const injuryMod = modules.animal_injury || {}

  const categoryChartData = useMemo(
    () => [
      { name: 'Fire', count: byCategory.forest_fire ?? 0 },
      { name: 'Deforest', count: byCategory.deforestation ?? 0 },
      { name: 'Landslide', count: byCategory.landslide ?? 0 },
      { name: 'Wildlife', count: byCategory.wildlife_sighting ?? 0 },
      { name: 'Injury', count: byCategory.injured_animal ?? 0 },
      { name: 'Hunting', count: byCategory.poaching_alert ?? 0 },
    ],
    [byCategory]
  )

  const criticalAndHighCount = (bySeverity.critical ?? 0) + (bySeverity.high ?? 0)
  const verifiedAndRespondingCount = (byStatus.verified ?? 0) + (byStatus.responding ?? 0)

  return (
    <div className="w-full max-w-full min-w-0 space-y-6 animate-fade-up">
      {/* Hero Banner */}
      <div className="relative overflow-hidden rounded-[28px] border border-[#A7BE9A]/60 shadow-card bg-[#344B36] text-white w-full min-w-0">
        <img
          src="/images/forest-canopy.jpg"
          alt="Aerial forest canopy corridor"
          className="absolute inset-0 w-full h-full object-cover opacity-35"
        />
        <div className="absolute inset-0 bg-gradient-to-r from-[#344B36]/95 via-[#344B36]/82 to-[#273A29]/65" />

        <div className="relative z-10 p-5 sm:p-7 xl:p-8 flex flex-col xl:flex-row xl:items-center xl:justify-between gap-5 min-w-0">
          <div className="min-w-0 flex-1 max-w-2xl">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#DCE9D5]/20 border border-[#DCE9D5]/30 text-[11px] font-semibold text-[#DCE9D5] mb-3 max-w-full">
              <Satellite className="w-3.5 h-3.5 shrink-0" />
              <span className="truncate">Unified Forest Officer Command • Real Operational Telemetry</span>
            </div>
            <h1 className="font-display text-xl sm:text-2xl lg:text-3xl font-bold tracking-tight text-white break-words">
              ForestVigil AI Unified Command Dashboard
            </h1>
            <p className="text-xs sm:text-sm text-[#DCE9D5]/90 mt-1.5 leading-relaxed">
              Coordinating {sectorSummaries.length || allSectors.length} forest sectors,{' '}
              {wildlifeMod.stations_online ?? 0}/{wildlifeMod.stations_total ?? cameraTraps.length} online camera traps,
              NASA FIRMS VIIRS thermal checks, Sentinel-2 screening, and veterinary triage.
            </p>
          </div>

          <div className="flex flex-col sm:flex-row sm:flex-wrap items-stretch sm:items-center gap-2.5 w-full xl:w-auto xl:justify-end">
            <button
              onClick={() => navigate('/wildlife')}
              className="px-4 py-2.5 min-h-[42px] rounded-xl bg-[#DCE9D5] text-[#344B36] text-xs font-bold hover:bg-white transition inline-flex items-center justify-center gap-1.5 shadow-sm max-w-full"
            >
              <span>Wildlife &amp; Triage</span>
              <ArrowUpRight className="w-3.5 h-3.5 shrink-0" />
            </button>
            <button
              onClick={() => navigate('/map')}
              className="px-4 py-2.5 min-h-[42px] rounded-xl bg-white/15 border border-white/25 text-white text-xs font-semibold hover:bg-white/25 transition inline-flex items-center justify-center gap-1.5 max-w-full"
            >
              <MapIcon className="w-3.5 h-3.5 shrink-0" />
              <span>Full Interactive Map</span>
            </button>
          </div>
        </div>
      </div>

      {/* Real vs Demo Transparency Banner */}
      <ModelNoticeBanner
        tone={filters.include_demo ? 'warning' : 'info'}
        title={
          filters.include_demo
            ? `Demo Samples Included in Incident Totals (${demoSummary.total_demo_incidents ?? 0} demo + real operational records)`
            : `Operational Real-Data Mode Active (${counts.total_incidents ?? 0} real incidents shown; ${demoSummary.total_demo_incidents ?? 0} demo records excluded)`
        }
        message={
          filters.include_demo
            ? 'Demo sample records are currently mixed into overall totals, charts, and the incident table for inspection. Module summary cards strictly reflect real database observations. Uncheck "Include Demo Data" to return to real-only counts.'
            : 'Demo sample records are excluded from operational totals and recent incident feeds. Unavailable ML weights report MODEL_NOT_CONFIGURED and uncomputed confidence scores display as Unavailable rather than 0%.'
        }
      />

      {/* API Error State */}
      {error && (
        <div className="rounded-2xl bg-[#F5D8C9] border border-[#795B45]/30 px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-sm text-[#633B2A]">
          <div className="flex items-center gap-2.5">
            <AlertCircle className="w-5 h-5 shrink-0" />
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={() => loadDashboard(filters)}
            className="px-3 py-1.5 rounded-xl bg-[#344B36] text-white text-xs font-semibold hover:bg-[#273A29] transition"
          >
            Retry
          </button>
        </div>
      )}

      {/* Unified Filter Bar */}
      <div className="bg-white border border-[#DCE9D5] rounded-[24px] p-4 sm:p-5 shadow-card space-y-3 w-full min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#795B45]">
            <Filter className="w-4 h-4 text-[#344B36] shrink-0" />
            Operational Filters
            {refreshing && (
              <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#344B36] normal-case ml-2">
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                Updating...
              </span>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <label className="inline-flex items-center gap-2 text-xs font-semibold text-[#344B36] bg-[#F7F5EC] border border-[#DCE9D5] px-3 py-1.5 rounded-xl cursor-pointer">
              <input
                type="checkbox"
                checked={filters.include_demo}
                onChange={(e) => updateFilter('include_demo', e.target.checked)}
                className="accent-[#795B45]"
              />
              Include Demo Data ({demoSummary.total_demo_incidents ?? 0})
            </label>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={resetFilters}
                className="inline-flex items-center gap-1 text-xs font-semibold px-3 py-1.5 rounded-xl bg-[#F5D8C9]/70 text-[#795B45] hover:bg-[#F5D8C9] transition"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Reset
              </button>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5 gap-3 min-w-0">
          <div className="min-w-0">
            <label className="block text-[11px] font-semibold text-[#77796F] mb-1">
              Forest Sector
            </label>
            <select
              value={filters.sector_id}
              onChange={(e) => updateFilter('sector_id', e.target.value)}
              className="w-full min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC] px-3 py-2 text-xs font-semibold text-[#344B36] focus:outline-none focus:ring-2 focus:ring-[#344B36]"
            >
              <option value="">All Sectors</option>
              {allSectors.map((sec) => (
                <option key={sec.id} value={String(sec.id)}>
                  {sec.code} — {sec.name}
                </option>
              ))}
            </select>
          </div>

          <div className="min-w-0">
            <label className="block text-[11px] font-semibold text-[#77796F] mb-1">
              Status
            </label>
            <select
              value={filters.status}
              onChange={(e) => updateFilter('status', e.target.value)}
              className="w-full min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC] px-3 py-2 text-xs font-semibold text-[#344B36] focus:outline-none focus:ring-2 focus:ring-[#344B36]"
            >
              <option value="all">All Statuses</option>
              <option value="pending">Pending Review</option>
              <option value="verified">Verified</option>
              <option value="responding">Responding</option>
              <option value="resolved">Resolved</option>
              <option value="rejected">Rejected / False</option>
            </select>
          </div>

          <div className="min-w-0">
            <label className="block text-[11px] font-semibold text-[#77796F] mb-1">
              Severity
            </label>
            <select
              value={filters.severity}
              onChange={(e) => updateFilter('severity', e.target.value)}
              className="w-full min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC] px-3 py-2 text-xs font-semibold text-[#344B36] focus:outline-none focus:ring-2 focus:ring-[#344B36]"
            >
              <option value="all">All Severities</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
          </div>

          <div className="min-w-0">
            <label className="block text-[11px] font-semibold text-[#77796F] mb-1">
              Date From
            </label>
            <input
              type="date"
              value={filters.date_from}
              onChange={(e) => updateFilter('date_from', e.target.value)}
              className="w-full min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC] px-3 py-2 text-xs font-semibold text-[#344B36] focus:outline-none focus:ring-2 focus:ring-[#344B36]"
            />
          </div>

          <div className="min-w-0">
            <label className="block text-[11px] font-semibold text-[#77796F] mb-1">
              Date To
            </label>
            <input
              type="date"
              value={filters.date_to}
              onChange={(e) => updateFilter('date_to', e.target.value)}
              className="w-full min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC] px-3 py-2 text-xs font-semibold text-[#344B36] focus:outline-none focus:ring-2 focus:ring-[#344B36]"
            />
          </div>
        </div>
      </div>

      {/* 6 Operational KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-4 min-w-0">
        <StatCard
          title={filters.include_demo ? 'Tracked Incidents' : 'Real Incidents'}
          value={loading ? '—' : counts.total_incidents ?? 0}
          subtitle={`${demoSummary.total_demo_incidents ?? 0} demo kept separate`}
          icon={ShieldCheck}
          accent="forest"
          onClick={() => navigate('/history')}
        />
        <StatCard
          title="Pending Review"
          value={loading ? '—' : byStatus.pending ?? 0}
          subtitle="Awaiting officer triage"
          icon={BellRing}
          accent="peach"
          onClick={() => navigate('/alerts')}
        />
        <StatCard
          title="Verified / Responding"
          value={loading ? '—' : verifiedAndRespondingCount}
          subtitle={`${byStatus.verified ?? 0} verified • ${byStatus.responding ?? 0} responding`}
          icon={CheckCircle2}
          accent="pastel"
          onClick={() => navigate('/history')}
        />
        <StatCard
          title="Resolved Cases"
          value={loading ? '—' : byStatus.resolved ?? 0}
          subtitle={`Verify rate: ${counts.verification_rate_pct ?? 0}%`}
          icon={Trees}
          accent="sage"
          onClick={() => navigate('/reports')}
        />
        <StatCard
          title="Critical & High"
          value={loading ? '—' : criticalAndHighCount}
          subtitle={`${bySeverity.critical ?? 0} critical • ${bySeverity.high ?? 0} high`}
          icon={AlertTriangle}
          accent="peach"
          onClick={() => navigate('/alerts')}
        />
        <StatCard
          title="FIRMS Fire Hotspots"
          value={loading ? '—' : fireMod.live_hotspots_count ?? 0}
          subtitle={`${fireMod.historical_hotspots_count ?? 0} historical • NASA VIIRS`}
          icon={Flame}
          accent="pastel"
          onClick={() => navigate('/fire-detection')}
        />
      </div>

      {/* 5 Monitoring Module Summary Cards */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-[#795B45]">
              Five-Module Real Surveillance Summary
            </h2>
            <p className="text-xs text-[#77796F]">
              Live metrics from NASA FIRMS, Sentinel-2 STAC, Copernicus DEM, camera traps, and field triage (excluding demo records).
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5 gap-4 min-w-0">
          {/* 1. Forest Fire */}
          <div
            onClick={() => navigate('/fire-detection')}
            className="min-w-0 bg-white border border-[#DCE9D5] hover:border-[#795B45]/60 rounded-[22px] p-5 shadow-card cursor-pointer transition flex flex-col justify-between space-y-3"
          >
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="w-9 h-9 rounded-xl bg-[#F5D8C9] text-[#795B45] flex items-center justify-center">
                  <Flame className="w-5 h-5" />
                </div>
                <span
                  className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                    fireMod.map_key_configured
                      ? 'bg-[#DCE9D5] text-[#344B36]'
                      : 'bg-[#F5D8C9] text-[#795B45]'
                  }`}
                >
                  {fireMod.map_key_configured ? 'NASA FIRMS Active' : 'Key Missing'}
                </span>
              </div>
              <h3 className="font-bold text-[#344B36] text-sm">1. Forest Fire Detection</h3>
              <p className="text-2xl font-bold font-display text-[#344B36]">
                {loading ? '—' : fireMod.live_hotspots_count ?? 0}{' '}
                <span className="text-xs font-normal text-[#77796F]">live hotspots</span>
              </p>
              <p className="text-xs text-[#77796F]">
                {(fireMod.live_hotspots_count ?? 0) === 0
                  ? 'Zero active VIIRS thermal hotspots reported in sectors.'
                  : `${fireMod.total_hotspots_count ?? 0} total hotspots stored.`}
              </p>
            </div>
            <div className="pt-2 border-t border-[#DCE9D5] text-[11px] text-[#795B45] space-y-0.5">
              <p>Fire incidents: {fireMod.incidents_count ?? 0}</p>
              <p className="truncate">
                Sync:{' '}
                {fireMod.last_successful_sync
                  ? formatDateTime(fireMod.last_successful_sync)
                  : 'Awaiting sync'}
              </p>
            </div>
          </div>

          {/* 2. Deforestation */}
          <div
            onClick={() => navigate('/deforestation')}
            className="min-w-0 bg-white border border-[#DCE9D5] hover:border-[#344B36]/60 rounded-[22px] p-5 shadow-card cursor-pointer transition flex flex-col justify-between space-y-3"
          >
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="w-9 h-9 rounded-xl bg-[#DCE9D5] text-[#344B36] flex items-center justify-center">
                  <Trees className="w-5 h-5" />
                </div>
                <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-[#F7F5EC] border border-[#DCE9D5] text-[#795B45]">
                  {deforMod.model_configured ? 'DL Ready' : 'NDVI Screen'}
                </span>
              </div>
              <h3 className="font-bold text-[#344B36] text-sm">2. Deforestation</h3>
              <p className="text-2xl font-bold font-display text-[#344B36]">
                {loading ? '—' : deforMod.comparisons_total ?? 0}{' '}
                <span className="text-xs font-normal text-[#77796F]">Sentinel-2 runs</span>
              </p>
              <p className="text-xs text-[#77796F]">
                Pending review: {deforMod.by_review_status?.pending_review ?? 0} • Promoted:{' '}
                {deforMod.promoted_incidents_count ?? 0}
              </p>
            </div>
            <div className="pt-2 border-t border-[#DCE9D5] text-[11px] text-[#795B45] space-y-0.5">
              <p>Indexed scenes: {deforMod.indexed_scenes_count ?? 0}</p>
              <p className="truncate">
                Latest:{' '}
                {deforMod.latest_comparison?.created_at
                  ? formatDateTime(deforMod.latest_comparison.created_at)
                  : 'No comparison yet'}
              </p>
            </div>
          </div>

          {/* 3. Landslide Detection */}
          <div
            onClick={() => navigate('/landslide')}
            className="min-w-0 bg-white border border-[#DCE9D5] hover:border-[#344B36]/60 rounded-[22px] p-5 shadow-card cursor-pointer transition flex flex-col justify-between space-y-3"
          >
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="w-9 h-9 rounded-xl bg-[#A7BE9A]/35 text-[#344B36] flex items-center justify-center">
                  <Mountain className="w-5 h-5" />
                </div>
                <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-[#F7F5EC] border border-[#DCE9D5] text-[#795B45]">
                  {landMod.model_configured ? 'DL Ready' : 'S2 + DEM + ERA5'}
                </span>
              </div>
              <h3 className="font-bold text-[#344B36] text-sm">3. Landslide Detection</h3>
              <p className="text-2xl font-bold font-display text-[#344B36]">
                {loading ? '—' : landMod.comparisons_total ?? 0}{' '}
                <span className="text-xs font-normal text-[#77796F]">screenings</span>
              </p>
              <p className="text-xs text-[#77796F]">
                Pending: {landMod.by_review_status?.pending_review ?? 0} • Responding:{' '}
                {landMod.by_review_status?.responding ?? 0}
              </p>
            </div>
            <div className="pt-2 border-t border-[#DCE9D5] text-[11px] text-[#795B45] space-y-0.5">
              <p>Real landslide incidents: {landMod.promoted_incidents_count ?? 0}</p>
              <p className="truncate">
                Latest:{' '}
                {landMod.latest_comparison?.created_at
                  ? formatDateTime(landMod.latest_comparison.created_at)
                  : 'No screening yet'}
              </p>
            </div>
          </div>

          {/* 4. Wildlife Monitoring */}
          <div
            onClick={() => navigate('/wildlife')}
            className="min-w-0 bg-white border border-[#DCE9D5] hover:border-[#344B36]/60 rounded-[22px] p-5 shadow-card cursor-pointer transition flex flex-col justify-between space-y-3"
          >
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="w-9 h-9 rounded-xl bg-[#DCE9D5] text-[#344B36] flex items-center justify-center">
                  <PawPrint className="w-5 h-5" />
                </div>
                <span
                  className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full ${
                    wildlifeMod.yolo_configured
                      ? 'bg-[#DCE9D5] text-[#344B36]'
                      : 'bg-[#F5D8C9] text-[#795B45]'
                  }`}
                >
                  {wildlifeMod.model_status || 'MODEL_NOT_CONFIGURED'}
                </span>
              </div>
              <h3 className="font-bold text-[#344B36] text-sm">4. Wildlife Monitoring</h3>
              <p className="text-2xl font-bold font-display text-[#344B36]">
                {loading ? '—' : wildlifeMod.unique_tracked_cases ?? 0}{' '}
                <span className="text-xs font-normal text-[#77796F]">unique cases</span>
              </p>
              <p className="text-xs text-[#77796F]">
                Camera traps: {wildlifeMod.camera_trap_uploads ?? 0} uploads • Manual:{' '}
                {wildlifeMod.manual_field_reports ?? 0}
              </p>
            </div>
            <div className="pt-2 border-t border-[#DCE9D5] text-[11px] text-[#795B45] space-y-0.5">
              <p>
                Sightings: {wildlifeMod.sightings_incidents_count ?? 0} • Hunting flags:{' '}
                {wildlifeMod.hunting_incidents_count ?? 0}
              </p>
              <p>
                Stations: {wildlifeMod.stations_online ?? 0}/{wildlifeMod.stations_total ?? 0} online
              </p>
            </div>
          </div>

          {/* 5. Animal Injury Triage */}
          <div
            onClick={() => navigate('/animal-injury')}
            className="min-w-0 bg-white border border-[#DCE9D5] hover:border-[#795B45]/60 rounded-[22px] p-5 shadow-card cursor-pointer transition flex flex-col justify-between space-y-3"
          >
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="w-9 h-9 rounded-xl bg-[#F5D8C9] text-[#795B45] flex items-center justify-center">
                  <HeartPulse className="w-5 h-5" />
                </div>
                <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-[#F5D8C9] text-[#633B2A]">
                  {injuryMod.unread_critical_veterinary_alerts ?? 0} Critical Alerts
                </span>
              </div>
              <h3 className="font-bold text-[#344B36] text-sm">5. Animal Injury Triage</h3>
              <p className="text-2xl font-bold font-display text-[#344B36]">
                {loading ? '—' : injuryMod.unique_cases_total ?? 0}{' '}
                <span className="text-xs font-normal text-[#77796F]">injured cases</span>
              </p>
              <p className="text-xs text-[#77796F]">
                Responding: {injuryMod.by_status?.responding ?? 0} • Verified:{' '}
                {injuryMod.by_status?.verified ?? 0} • Resolved:{' '}
                {injuryMod.by_status?.resolved ?? 0}
              </p>
            </div>
            <div className="pt-2 border-t border-[#DCE9D5] text-[11px] text-[#795B45] space-y-0.5">
              <p className="truncate">
                Units:{' '}
                {injuryMod.responding_units?.length
                  ? injuryMod.responding_units.join(', ')
                  : 'None dispatched'}
              </p>
              <p className="font-mono text-[10px]">
                {injuryMod.model_status || 'MODEL_NOT_CONFIGURED'}
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Feed Synchronization Strip */}
      <div className="bg-white border border-[#DCE9D5] rounded-[24px] p-4 sm:p-5 shadow-card space-y-3 min-w-0 w-full">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
          <div className="min-w-0">
            <h2 className="text-sm font-bold text-[#795B45] uppercase tracking-wider">
              Automated Feed Synchronization &amp; Data Sources
            </h2>
            <p className="text-xs text-[#77796F]">
              {wsConnected
                ? 'WebSocket live channel active (30s fallback polling)'
                : 'Periodic 30s dashboard refresh active'}
            </p>
          </div>
          <button
            onClick={handleSyncNow}
            disabled={syncingNow}
            className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 min-h-[40px] rounded-xl bg-[#344B36] text-white text-xs font-semibold hover:bg-[#273A29] transition disabled:opacity-60 self-start sm:self-auto"
          >
            <RefreshCw className={`w-3.5 h-3.5 shrink-0 ${syncingNow ? 'animate-spin' : ''}`} />
            {syncingNow ? 'Syncing Feeds...' : 'Sync All Feeds Now'}
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 text-xs min-w-0">
          {[
            {
              label: 'Near-Real-Time Data',
              name: 'NASA FIRMS Fire Feed',
              job: syncInfo.jobs?.firms_sync,
            },
            {
              label: 'Periodic Satellite Imagery',
              name: 'Sentinel-2 STAC Sync',
              job: syncInfo.jobs?.sentinel2_sync,
            },
            {
              label: 'Camera-Trap Updates',
              name: 'Camera-Trap Inbox',
              job: syncInfo.jobs?.camera_trap_sync,
            },
            {
              label: 'Manual Field Reports',
              name: 'Officer & Ranger Portal',
              job: { last_status: 'ready', last_successful_sync: null },
              alwaysReady: true,
            },
          ].map((feed) => {
            const ok = feed.alwaysReady || feed.job?.last_status === 'success'
            const failed = feed.job?.last_status === 'failed'
            const skipped = feed.job?.last_status === 'skipped'
            return (
              <div
                key={feed.name}
                className="min-w-0 rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-3.5 space-y-1"
              >
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-[#795B45] min-w-0">
                    {feed.label}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-bold shrink-0 ${
                      ok
                        ? 'bg-[#DCE9D5] text-[#344B36]'
                        : failed || skipped
                          ? 'bg-[#F5D8C9] text-[#795B45]'
                          : 'bg-[#EFEFE9] text-[#77796F]'
                    }`}
                  >
                    {feed.alwaysReady
                      ? 'Available'
                      : feed.job?.currently_running
                        ? 'Syncing...'
                        : ok
                          ? 'Synced'
                          : skipped
                            ? 'Key Missing'
                            : failed
                              ? 'Error'
                              : 'Pending'}
                  </span>
                </div>
                <p className="font-bold text-[#344B36] break-words">{feed.name}</p>
                <p className="text-[11px] text-[#77796F] break-words">
                  {feed.alwaysReady
                    ? 'Verified staff & triage input'
                    : feed.job?.last_successful_sync
                      ? `Last sync: ${formatDateTime(feed.job.last_successful_sync)}`
                      : feed.job?.last_message || 'Awaiting first sync'}
                </p>
              </div>
            )
          })}
        </div>
      </div>

      {/* Charts Section */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 min-w-0">
        <div className="lg:col-span-7 min-w-0 bg-white border border-[#DCE9D5] rounded-[24px] p-4 sm:p-6 shadow-card">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-5">
            <div className="min-w-0">
              <h2 className="text-lg font-bold text-[#795B45]">Incident &amp; Hotspot Timeline</h2>
              <p className="text-xs text-[#77796F]">
                Chronological counts matching active filters ({filters.include_demo ? 'with demo' : 'real only'})
              </p>
            </div>
            <span className="text-xs font-semibold px-3 py-1 rounded-full bg-[#DCE9D5] text-[#344B36]">
              Verification Rate: {counts.verification_rate_pct ?? 0}%
            </span>
          </div>
          <div className="h-60 sm:h-64 w-full min-w-0">
            {timeSeries.length === 0 && !loading ? (
              <div className="h-full rounded-2xl bg-[#F7F5EC] border border-dashed border-[#A7BE9A] flex items-center justify-center text-xs text-[#77796F]">
                No incident timeline points match the current filters.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={timeSeries} margin={{ top: 6, right: 8, left: -16, bottom: 0 }}>
                  <defs>
                    <linearGradient id="forestTrendGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#344B36" stopOpacity={0.32} />
                      <stop offset="95%" stopColor="#DCE9D5" stopOpacity={0.05} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#DCE9D5" vertical={false} />
                  <XAxis dataKey="date" interval="preserveStartEnd" tick={{ fill: '#77796F', fontSize: 11 }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fill: '#77796F', fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#F7F5EC',
                      borderColor: '#A7BE9A',
                      borderRadius: '14px',
                      color: '#344B36',
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="total"
                    name="Incidents"
                    stroke="#344B36"
                    strokeWidth={2.5}
                    fill="url(#forestTrendGrad)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="lg:col-span-5 min-w-0 bg-white border border-[#DCE9D5] rounded-[24px] p-4 sm:p-6 shadow-card">
          <h2 className="text-lg font-bold text-[#795B45]">Incidents by Category</h2>
          <p className="text-xs text-[#77796F] mb-5">
            Distribution across surveillance modules ({filters.include_demo ? 'with demo' : 'real only'})
          </p>
          <div className="h-60 sm:h-64 w-full min-w-0">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={categoryChartData} margin={{ top: 6, right: 6, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#DCE9D5" vertical={false} />
                <XAxis dataKey="name" interval={0} tick={{ fill: '#77796F', fontSize: 10 }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fill: '#77796F', fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#F7F5EC',
                    borderColor: '#A7BE9A',
                    borderRadius: '14px',
                    color: '#344B36',
                  }}
                />
                <Bar dataKey="count" name="Incidents" radius={[10, 10, 0, 0]}>
                  {categoryChartData.map((_, index) => (
                    <Cell key={index} fill={BAR_COLORS[index % BAR_COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Pending Alerts + Map Overview */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 min-w-0">
        <div className="lg:col-span-5 min-w-0 bg-white border border-[#DCE9D5] rounded-[24px] p-4 sm:p-6 shadow-card flex flex-col">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <div className="min-w-0">
              <h2 className="text-lg font-bold text-[#795B45]">Unread Emergency Alerts</h2>
              <p className="text-xs text-[#77796F]">
                Live unread alerts matching active filters ({pendingAlerts.length})
              </p>
            </div>
            <button
              onClick={() => navigate('/alerts')}
              className="text-xs font-semibold px-3 py-2 min-h-[40px] rounded-xl bg-[#F5D8C9] text-[#795B45] hover:bg-[#eec6b2] transition shrink-0"
            >
              Open Alerts
            </button>
          </div>

          <div className="space-y-3 flex-1 max-h-[380px] overflow-y-auto pr-1">
            {pendingAlerts.map((alert) => (
              <div
                key={alert.id}
                onClick={() => {
                  const matched = recentIncidents.find((r) => r.id === alert.incident_id)
                  if (matched) openIncidentModal(matched)
                  else navigate('/alerts')
                }}
                className="p-3.5 rounded-2xl bg-[#F7F5EC] border border-[#F5D8C9] hover:border-[#795B45]/50 cursor-pointer transition space-y-1.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-[11px] font-mono font-bold text-[#795B45]">
                      {alert.incident_code || `INC-${alert.incident_id}`}
                    </span>
                    <SeverityBadge severity={(alert.priority || 'medium').toLowerCase()} />
                    {alert.incident_status && <StatusBadge status={alert.incident_status} />}
                  </div>
                  {alert.is_demo && <DataSourceBadge isDemo />}
                </div>
                <p className="text-xs font-semibold text-[#344B36] line-clamp-2 break-words">
                  {alert.message}
                </p>
                <p className="text-[11px] text-[#77796F]">
                  {formatDateTime(alert.created_at)}
                </p>
              </div>
            ))}
            {pendingAlerts.length === 0 && !loading && (
              <div className="py-10 text-center text-xs text-[#77796F] bg-[#F7F5EC] rounded-2xl border border-dashed border-[#A7BE9A]">
                No unread operational alerts match the current filters.
              </div>
            )}
          </div>
        </div>

        {/* Embedded Surveillance Map */}
        <div className="lg:col-span-7 min-w-0 bg-white border border-[#DCE9D5] rounded-[24px] p-4 sm:p-6 shadow-card flex flex-col space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0">
              <h2 className="text-lg font-bold text-[#795B45]">Geospatial Surveillance Snapshot</h2>
              <p className="text-xs text-[#77796F]">
                Filtered incidents, forest sectors, camera-trap stations, and live FIRMS hotspots
              </p>
            </div>
            <button
              onClick={() => navigate('/map')}
              className="text-xs font-semibold px-3 py-2 min-h-[40px] rounded-xl bg-[#DCE9D5] text-[#344B36] hover:bg-[#cce0c1] transition shrink-0"
            >
              Expand Map
            </button>
          </div>
          <div className="w-full max-w-full min-w-0 rounded-2xl overflow-hidden border border-[#DCE9D5]">
            <ForestMap
              incidents={recentIncidents}
              sectors={sectorSummaries}
              cameraTraps={cameraTraps}
              hotspots={firmsHotspots}
              heightClass="h-[260px] sm:h-[340px]"
              onSelectIncident={openIncidentModal}
            />
          </div>
        </div>
      </div>

      {/* Forest Sector Overview */}
      <div className="bg-white border border-[#DCE9D5] rounded-[24px] p-4 sm:p-6 shadow-card space-y-4 min-w-0 w-full">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            <h2 className="text-lg font-bold text-[#795B45]">Forest Sector Overview</h2>
            <p className="text-xs text-[#77796F]">
              Per-sector operational incidents, satellite comparisons, canopy health, and active camera traps
            </p>
          </div>
          <button
            onClick={() => navigate('/monitoring')}
            className="text-xs font-semibold px-3 py-2 min-h-[40px] rounded-xl bg-[#DCE9D5] text-[#344B36] hover:bg-[#cce0c1] transition shrink-0"
          >
            Sector Details
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5 min-w-0">
          {sectorSummaries.map((s) => (
            <div
              key={s.id}
              onClick={() => navigate('/monitoring')}
              className="min-w-0 rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] hover:border-[#A7BE9A] p-4 cursor-pointer transition flex flex-col justify-between space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <span className="text-[10px] font-mono font-bold text-[#795B45] bg-[#DCE9D5] px-2 py-0.5 rounded-md">
                    {s.code}
                  </span>
                  <p className="text-sm font-bold text-[#344B36] mt-1.5 truncate">{s.name}</p>
                  <p className="text-[11px] text-[#77796F]">
                    {s.incident_count} incident(s) • {s.satellite_comparisons} comparisons
                  </p>
                </div>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-semibold shrink-0 ${
                    s.imagery_status === 'Available'
                      ? 'bg-[#DCE9D5] text-[#344B36]'
                      : 'bg-[#F5D8C9] text-[#795B45]'
                  }`}
                >
                  {s.imagery_status}
                </span>
              </div>

              <div>
                <div className="flex justify-between text-[11px] font-semibold text-[#344B36] mb-1">
                  <span>Canopy: {s.canopy_cover_pct}%</span>
                  <span className="text-[#77796F]">NDVI {s.ndvi_mean}</span>
                </div>
                <div className="w-full h-2 rounded-full bg-[#DCE9D5] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[#344B36] transition-all duration-500"
                    style={{ width: `${Math.min(100, s.canopy_cover_pct)}%` }}
                  />
                </div>
              </div>

              <div className="flex items-center justify-between text-[11px] text-[#77796F] pt-1 border-t border-[#DCE9D5]/70">
                <span className="inline-flex items-center gap-1">
                  <Cloud className="w-3.5 h-3.5 text-[#795B45]" />
                  {s.cloud_cover_pct}% cloud
                </span>
                <span>
                  {s.camera_traps_online}/{s.camera_traps_total} traps
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Recent Incidents Table */}
      <div className="bg-white border border-[#DCE9D5] rounded-[24px] p-4 sm:p-6 shadow-card min-w-0 w-full">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
          <div className="min-w-0">
            <h2 className="text-lg font-bold text-[#795B45]">Recent Incidents Log</h2>
            <p className="text-xs text-[#77796F]">
              Click any incident to review protected evidence, coordinates, verification notes, and audit history.
            </p>
          </div>
          <button
            onClick={() => navigate('/history')}
            className="text-xs font-semibold text-white bg-[#344B36] hover:bg-[#273A29] px-4 py-2 min-h-[40px] rounded-xl transition self-start sm:self-auto shrink-0"
          >
            View Full History
          </button>
        </div>

        <div className="w-full max-w-full overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-[#DCE9D5] text-[11px] font-bold uppercase tracking-wider text-[#77796F]">
                <th className="py-3 pr-4">Incident ID</th>
                <th className="py-3 pr-4">Title</th>
                <th className="py-3 pr-4">Category</th>
                <th className="py-3 pr-4">Severity</th>
                <th className="py-3 pr-4">Status</th>
                <th className="py-3 pr-4">Location</th>
                <th className="py-3">Detected Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F7F5EC] text-sm">
              {loading && recentIncidents.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-xs text-[#77796F]">
                    <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2 text-[#344B36]" />
                    Loading operational dashboard data...
                  </td>
                </tr>
              ) : recentIncidents.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-sm text-[#77796F]">
                    <AlertTriangle className="w-5 h-5 mx-auto mb-2 text-[#795B45]" />
                    No {filters.include_demo ? '' : 'real '}incidents match the selected filters.
                  </td>
                </tr>
              ) : (
                recentIncidents.map((inc) => (
                  <tr
                    key={inc.id}
                    onClick={() => openIncidentModal(inc)}
                    className="hover:bg-[#F7F5EC] cursor-pointer transition"
                  >
                    <td className="py-3.5 pr-4 whitespace-nowrap">
                      <div className="flex items-center gap-2.5">
                        {inc.image_url && (
                          <ProtectedImage
                            src={inc.image_url}
                            alt={inc.incident_code}
                            className="w-10 h-10 rounded-xl object-cover border border-[#DCE9D5] shrink-0"
                          />
                        )}
                        <div>
                          <p className="text-xs font-mono font-bold text-[#795B45]">
                            {inc.incident_code}
                          </p>
                          <div className="mt-0.5">
                            <DataSourceBadge isDemo={inc.is_demo} dataSource={inc.data_source} />
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="py-3.5 pr-4">
                      <p className="font-semibold text-[#344B36]">{inc.title}</p>
                      <p className="text-[11px] text-[#77796F]">
                        Confidence: {inc.confidence_available ? inc.confidence_display : 'Unavailable'}
                        {inc.assigned_unit ? ` • Unit: ${inc.assigned_unit}` : ''}
                      </p>
                    </td>
                    <td className="py-3.5 pr-4">
                      <CategoryBadge category={inc.category} />
                    </td>
                    <td className="py-3.5 pr-4">
                      <SeverityBadge severity={inc.severity} />
                    </td>
                    <td className="py-3.5 pr-4">
                      <StatusBadge status={inc.status} />
                    </td>
                    <td className="py-3.5 pr-4">
                      <p className="text-xs font-medium text-[#344B36]">{inc.location_name}</p>
                      <p className="text-[11px] text-[#77796F]">
                        {formatCoords(inc.latitude, inc.longitude)}
                      </p>
                    </td>
                    <td className="py-3.5 text-xs text-[#77796F] whitespace-nowrap">
                      {formatDateTime(inc.detected_at)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <IncidentDetailModal
        incident={selectedIncident}
        onClose={() => setSelectedIncident(null)}
        onUpdated={(updated) => {
          setSelectedIncident(updated)
          loadDashboard(filters)
          window.dispatchEvent(new Event('forestvigil:incidents-updated'))
        }}
      />
    </div>
  )
}
