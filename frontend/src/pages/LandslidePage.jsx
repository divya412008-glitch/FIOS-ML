import React, { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  CloudRain,
  Loader2,
  MapPin,
  Mountain,
  Navigation,
  Satellite,
  ShieldAlert,
  XCircle,
} from 'lucide-react'
import { AnalysisWorkspace } from '../components/ui/AnalysisWorkspace'
import { ModelNoticeBanner } from '../components/ui/Badges'
import { api } from '../services/api'
import { formatCoords, formatDateTime, parseMetadata } from '../utils/formatters'

function isoDate(d) {
  return d.toISOString().slice(0, 10)
}

const REVIEW_BADGES = {
  pending_review: { label: 'Pending Review', cls: 'bg-[#F5D8C9] text-[#795B45]' },
  potential_landslide_verified: { label: 'Verified Potential Landslide', cls: 'bg-[#DCE9D5] text-[#344B36]' },
  responding: { label: 'Responding / Field Dispatch', cls: 'bg-[#A7BE9A]/50 text-[#273A29]' },
  escalated_field_check: { label: 'Escalated for Field Check', cls: 'bg-[#A7BE9A]/50 text-[#273A29]' },
  false_positive: { label: 'Rejected / False Positive', cls: 'bg-[#EFEFE9] text-[#77796F]' },
}

export function LandslidePage() {
  const [modeTab, setModeTab] = useState('satellite')

  const today = new Date()
  const ninetyDaysAgo = new Date(today.getTime() - 90 * 24 * 60 * 60 * 1000)

  const [sectors, setSectors] = useState([])
  const [sectorId, setSectorId] = useState('')
  const [startDate, setStartDate] = useState(isoDate(ninetyDaysAgo))
  const [endDate, setEndDate] = useState(isoDate(today))
  const [maxCloud, setMaxCloud] = useState('35')
  const [minSlope, setMinSlope] = useState('15')

  const [candidates, setCandidates] = useState([])
  const [loadingCandidates, setLoadingCandidates] = useState(false)
  const [baselineSceneId, setBaselineSceneId] = useState('')
  const [currentSceneId, setCurrentSceneId] = useState('')
  const [createAlert, setCreateAlert] = useState(false)

  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const [analysisOut, setAnalysisOut] = useState(null)
  const [historyList, setHistoryList] = useState([])

  const [reviewNotes, setReviewNotes] = useState('')
  const [reviewSaving, setReviewSaving] = useState(false)

  const loadInitial = async () => {
    try {
      const [secRes, compRes] = await Promise.all([
        api.getSectors(),
        api.getSatelliteComparisons().catch(() => []),
      ])
      setSectors(secRes || [])
      setHistoryList((compRes || []).filter((c) => c.analysis_task === 'landslide' && c.overlay_image_url))
      if (secRes?.length && !sectorId) {
        const sv = secRes.find((s) => s.code.includes('SVP')) || secRes[0]
        setSectorId(String(sv.id))
      }
    } catch {
      // handled gracefully
    }
  }

  useEffect(() => {
    loadInitial()
  }, [])

  const loadCandidates = async (sid = sectorId) => {
    if (!sid) return
    setLoadingCandidates(true)
    setError('')
    try {
      const res = await api.getLandslideCandidates({
        sector_id: sid,
        start_date: startDate,
        end_date: endDate,
        max_cloud_cover: maxCloud,
      })
      const list = res.scenes || []
      setCandidates(list)
      if (list.length >= 2) {
        setCurrentSceneId(list[0].scene_id)
        const latestDay = list[0].acq_day
        const older = list.find((s) => s.acq_day !== latestDay) || list[1]
        setBaselineSceneId(older.scene_id)
      } else {
        setCurrentSceneId(list[0]?.scene_id || '')
        setBaselineSceneId('')
      }
    } catch (err) {
      setError(err.message || 'Could not load Sentinel-2 scenes.')
    } finally {
      setLoadingCandidates(false)
    }
  }

  useEffect(() => {
    if (sectorId) {
      loadCandidates(sectorId)
    }
  }, [sectorId])

  const handleRunScreening = async (e) => {
    e.preventDefault()
    if (!sectorId) return
    setRunning(true)
    setError('')
    try {
      const res = await api.compareLandslideScenes({
        sector_id: Number(sectorId),
        baseline_scene_id: baselineSceneId || null,
        current_scene_id: currentSceneId || null,
        start_date: startDate,
        end_date: endDate,
        max_cloud_cover: Number(maxCloud),
        min_slope_deg: Number(minSlope),
        create_incident_for_review: createAlert,
      })
      setAnalysisOut(res)
      const compRes = await api.getSatelliteComparisons().catch(() => [])
      setHistoryList((compRes || []).filter((c) => c.analysis_task === 'landslide' && c.overlay_image_url))
      if (createAlert) {
        window.dispatchEvent(new Event('forestvigil:incidents-updated'))
      }
    } catch (err) {
      setError(err.message || 'Landslide screening failed.')
    } finally {
      setRunning(false)
    }
  }

  const handleReview = async (comparisonId, statusVal) => {
    setReviewSaving(true)
    setError('')
    try {
      const updated = await api.reviewLandslideComparison(comparisonId, {
        review_status: statusVal,
        review_notes: reviewNotes || `Officer set landslide review status to ${statusVal.replace(/_/g, ' ')}.`,
      })
      if (analysisOut?.comparison?.id === comparisonId) {
        setAnalysisOut({ ...analysisOut, comparison: updated })
      }
      setHistoryList((prev) => prev.map((c) => (c.id === comparisonId ? updated : c)))
      setReviewNotes('')
      window.dispatchEvent(new Event('forestvigil:incidents-updated'))
    } catch (err) {
      setError(err.message || 'Failed to save officer review.')
    } finally {
      setReviewSaving(false)
    }
  }

  const activeComp = analysisOut?.comparison || null
  const activeExtra = activeComp ? parseMetadata(activeComp.extra_metadata_json) : {}
  const dem = analysisOut?.dem || activeExtra?.dem || null
  const rainfall = analysisOut?.rainfall || activeExtra?.rainfall || null
  const activeSector = analysisOut?.sector || sectors.find((s) => s.id === activeComp?.sector_id)

  return (
    <div className="w-full max-w-full min-w-0 space-y-6 animate-fade-up">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl sm:text-3xl font-bold text-[#795B45] font-display">
            Satellite-Based Landslide Monitoring
          </h1>
          <p className="text-sm text-[#77796F] mt-1">
            Combine bi-temporal Sentinel-2 L2A bare-soil change, Copernicus GLO-30 DEM slope, and Open-Meteo rainfall records.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 p-1 rounded-2xl bg-white border border-[#DCE9D5] self-start sm:self-auto">
          <button
            type="button"
            onClick={() => setModeTab('satellite')}
            className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition ${
              modeTab === 'satellite'
                ? 'bg-[#344B36] text-white'
                : 'text-[#795B45] hover:text-[#344B36]'
            }`}
          >
            Sentinel-2 + DEM Screening
          </button>
          <button
            type="button"
            onClick={() => setModeTab('upload')}
            className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition ${
              modeTab === 'upload'
                ? 'bg-[#344B36] text-white'
                : 'text-[#795B45] hover:text-[#344B36]'
            }`}
          >
            Manual Image Upload
          </button>
        </div>
      </div>

      {modeTab === 'upload' ? (
        <AnalysisWorkspace
          title="Manual Hill-Slope Scar Upload"
          subtitle="Analyze uploaded post-rain hill-slope captures for exposed soil/rock scars."
          bannerTitle="Manual Terrain Baseline (OpenCV Soil & Edge Screening)"
          bannerMessage="Uses bare-soil chromaticity and Canny edge density on an uploaded capture. Trained U-Net / Random Forest weights attach in a later phase."
          primaryLabel="Upload Hill-Slope / Terrain Image"
          endpointFn={api.analyzeLandslide}
          defaultCoords={{
            lat: 11.1298,
            lng: 76.4581,
            location: 'Silent Valley Buffer Slope 4',
          }}
          onIncidentCreated={() =>
            window.dispatchEvent(new Event('forestvigil:incidents-updated'))
          }
        />
      ) : (
        <div className="space-y-6">
          <ModelNoticeBanner
            tone="warning"
            title="Scientific Screening Notice — Trained Landslide ML Weights Not Configured"
            message="Image differences combined with DEM slope and rainfall indicate suspicious bare-soil exposure on steep terrain, NOT confirmed landslides. Trained U-Net / Random Forest landslide weights (landslide_unet.pth) are not configured yet; officer ground verification is required."
          />

          <form
            onSubmit={handleRunScreening}
            className="bg-white border border-[#DCE9D5] rounded-[24px] p-4 sm:p-6 shadow-card space-y-4 min-w-0"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 xl:grid-cols-12 gap-3 min-w-0">
              <div className="sm:col-span-2 lg:col-span-6 xl:col-span-3 min-w-0">
                <label className="block text-[11px] font-bold uppercase text-[#795B45] mb-1">
                  Forest Sector
                </label>
                <select
                  value={sectorId}
                  onChange={(e) => setSectorId(e.target.value)}
                  className="w-full min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC]/60 px-3 py-2 text-xs font-semibold text-[#344B36]"
                >
                  {sectors.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.code} — {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="lg:col-span-2 min-w-0">
                <label className="block text-[11px] font-bold uppercase text-[#795B45] mb-1">
                  Start Date
                </label>
                <div className="relative min-w-0">
                  <Calendar className="w-3.5 h-3.5 text-[#77796F] absolute left-2.5 top-2.5 pointer-events-none" />
                  <input
                    type="date"
                    value={startDate}
                    onChange={(e) => setStartDate(e.target.value)}
                    className="w-full min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-white pl-8 pr-2 py-2 text-xs text-[#344B36]"
                  />
                </div>
              </div>

              <div className="lg:col-span-2 min-w-0">
                <label className="block text-[11px] font-bold uppercase text-[#795B45] mb-1">
                  End Date
                </label>
                <div className="relative min-w-0">
                  <Calendar className="w-3.5 h-3.5 text-[#77796F] absolute left-2.5 top-2.5 pointer-events-none" />
                  <input
                    type="date"
                    value={endDate}
                    onChange={(e) => setEndDate(e.target.value)}
                    className="w-full min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-white pl-8 pr-2 py-2 text-xs text-[#344B36]"
                  />
                </div>
              </div>

              <div className="lg:col-span-1 xl:col-span-2 min-w-0">
                <label className="block text-[11px] font-bold uppercase text-[#795B45] mb-1">
                  Max Cloud %
                </label>
                <select
                  value={maxCloud}
                  onChange={(e) => setMaxCloud(e.target.value)}
                  className="w-full min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
                >
                  <option value="20">≤ 20%</option>
                  <option value="35">≤ 35%</option>
                  <option value="50">≤ 50%</option>
                  <option value="80">≤ 80%</option>
                </select>
              </div>

              <div className="lg:col-span-1 min-w-0">
                <label className="block text-[11px] font-bold uppercase text-[#795B45] mb-1">
                  Slope ≥
                </label>
                <select
                  value={minSlope}
                  onChange={(e) => setMinSlope(e.target.value)}
                  className="w-full min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-white px-2 py-2 text-xs font-semibold text-[#344B36]"
                >
                  <option value="10">10°</option>
                  <option value="15">15°</option>
                  <option value="20">20°</option>
                  <option value="25">25°</option>
                </select>
              </div>

              <div className="sm:col-span-2 lg:col-span-6 xl:col-span-2 flex items-end min-w-0">
                <button
                  type="button"
                  onClick={() => loadCandidates()}
                  disabled={loadingCandidates || !sectorId}
                  className="w-full py-2 px-3 rounded-xl bg-[#DCE9D5] hover:bg-[#c8dec0] text-[#344B36] text-xs font-semibold transition disabled:opacity-60"
                >
                  {loadingCandidates ? 'Loading...' : 'Load Passes'}
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-bold uppercase text-[#795B45] mb-1">
                  Before Sentinel-2 Scene
                </label>
                <select
                  value={baselineSceneId}
                  onChange={(e) => setBaselineSceneId(e.target.value)}
                  className="w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC]/60 px-3 py-2 text-xs text-[#344B36]"
                >
                  {candidates.length === 0 && <option value="">No passes loaded</option>}
                  {candidates.map((c) => (
                    <option key={c.scene_id} value={c.scene_id}>
                      {c.acq_day} • Cloud {c.cloud_cover_pct}% • {c.scene_id.slice(0, 28)}...
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-bold uppercase text-[#795B45] mb-1">
                  After Sentinel-2 Scene
                </label>
                <select
                  value={currentSceneId}
                  onChange={(e) => setCurrentSceneId(e.target.value)}
                  className="w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC]/60 px-3 py-2 text-xs text-[#344B36]"
                >
                  {candidates.length === 0 && <option value="">No passes loaded</option>}
                  {candidates.map((c) => (
                    <option key={c.scene_id} value={c.scene_id}>
                      {c.acq_day} • Cloud {c.cloud_cover_pct}% • {c.scene_id.slice(0, 28)}...
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-1">
              <label className="inline-flex items-center gap-2 text-xs text-[#344B36] cursor-pointer">
                <input
                  type="checkbox"
                  checked={createAlert}
                  onChange={(e) => setCreateAlert(e.target.checked)}
                  className="accent-[#344B36] w-4 h-4"
                />
                <span>Also queue pending landslide alert for officer triage</span>
              </label>

              <button
                type="submit"
                disabled={running || !sectorId}
                className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-[#344B36] hover:bg-[#273A29] text-white text-xs font-semibold shadow-soft transition disabled:opacity-60"
              >
                {running ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Analyzing Imagery, DEM &amp; Rainfall...
                  </>
                ) : (
                  <>
                    <Mountain className="w-4 h-4" />
                    Run Landslide Screening
                  </>
                )}
              </button>
            </div>

            {error && (
              <div className="rounded-2xl bg-[#F5D8C9] border border-[#795B45]/25 px-4 py-3 text-xs font-medium text-[#633B2A] flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}
          </form>

          {activeComp && (
            <div className="bg-white border border-[#DCE9D5] rounded-[24px] p-6 shadow-card space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#F7F5EC] pb-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2 mb-1">
                    <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-[#DCE9D5] text-[#344B36]">
                      Potential Landslide Screening
                    </span>
                    <span
                      className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                        (REVIEW_BADGES[activeComp.review_status] || REVIEW_BADGES.pending_review).cls
                      }`}
                    >
                      {(REVIEW_BADGES[activeComp.review_status] || REVIEW_BADGES.pending_review).label}
                    </span>
                  </div>
                  <h2 className="text-lg font-bold text-[#795B45]">
                    {activeSector?.name || 'Sector'} • Multi-Source Terrain &amp; Bare-Soil Screening
                  </h2>
                  <p className="text-xs text-[#77796F] flex flex-wrap items-center gap-2 mt-0.5">
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="w-3.5 h-3.5 text-[#795B45]" />
                      {formatCoords(activeSector?.latitude, activeSector?.longitude)}
                    </span>
                    <span>•</span>
                    <span>{activeComp.source_provider}</span>
                  </p>
                </div>

                <div className="text-right">
                  <p className="text-[11px] uppercase font-bold text-[#77796F]">
                    Suspicious Steep Bare-Soil
                  </p>
                  <p className="font-display text-3xl font-bold text-[#795B45]">
                    {activeComp.vegetation_loss_pct ?? 0}%
                  </p>
                </div>
              </div>

              {/* DEM Slope + Genuine Rainfall Telemetry Cards */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-4 space-y-2 text-xs min-w-0">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-[#344B36] flex items-center gap-1.5">
                      <Mountain className="w-4 h-4 text-[#795B45] shrink-0" />
                      DEM Elevation &amp; Terrain Slope
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-md font-semibold shrink-0 ${
                        dem?.available ? 'bg-[#DCE9D5] text-[#344B36]' : 'bg-[#F5D8C9] text-[#795B45]'
                      }`}
                    >
                      {dem?.available ? 'Copernicus DEM Active' : 'DEM Unavailable'}
                    </span>
                  </div>
                  {dem?.available ? (
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1">
                      <div className="bg-white rounded-xl p-2.5 border border-[#DCE9D5]">
                        <p className="text-[10px] text-[#77796F] uppercase font-bold">Elevation</p>
                        <p className="font-bold text-[#344B36]">
                          {dem.elev_min_m}–{dem.elev_max_m} m
                        </p>
                      </div>
                      <div className="bg-white rounded-xl p-2.5 border border-[#DCE9D5]">
                        <p className="text-[10px] text-[#77796F] uppercase font-bold">Mean / Max Slope</p>
                        <p className="font-bold text-[#344B36]">
                          {dem.mean_slope_deg}° / {dem.max_slope_deg}°
                        </p>
                      </div>
                      <div className="bg-white rounded-xl p-2.5 border border-[#DCE9D5]">
                        <p className="text-[10px] text-[#77796F] uppercase font-bold">Steep Zone</p>
                        <p className="font-bold text-[#795B45]">
                          {activeExtra?.steep_area_pct ?? '—'}%
                        </p>
                      </div>
                    </div>
                  ) : (
                    <p className="text-[#795B45]">{dem?.message || 'Elevation data unavailable.'}</p>
                  )}
                  <p className="text-[11px] text-[#77796F] break-words">Source: {dem?.source || 'Copernicus GLO-30 DEM'}</p>
                </div>

                <div className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-4 space-y-2 text-xs min-w-0">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-[#344B36] flex items-center gap-1.5">
                      <CloudRain className="w-4 h-4 text-[#795B45] shrink-0" />
                      Historical Rainfall Observation
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-md font-semibold shrink-0 ${
                        rainfall?.available ? 'bg-[#DCE9D5] text-[#344B36]' : 'bg-[#F5D8C9] text-[#795B45]'
                      }`}
                    >
                      {rainfall?.available ? 'Open-Meteo ERA5' : 'Unavailable'}
                    </span>
                  </div>
                  {rainfall?.available ? (
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1">
                      <div className="bg-white rounded-xl p-2.5 border border-[#DCE9D5]">
                        <p className="text-[10px] text-[#77796F] uppercase font-bold">Total Rain</p>
                        <p className="font-bold text-[#344B36]">{rainfall.total_rainfall_mm} mm</p>
                      </div>
                      <div className="bg-white rounded-xl p-2.5 border border-[#DCE9D5]">
                        <p className="text-[10px] text-[#77796F] uppercase font-bold">Max Daily</p>
                        <p className="font-bold text-[#795B45]">
                          {rainfall.max_daily_rainfall_mm} mm
                        </p>
                      </div>
                      <div className="bg-white rounded-xl p-2.5 border border-[#DCE9D5]">
                        <p className="text-[10px] text-[#77796F] uppercase font-bold">Peak Date</p>
                        <p className="font-bold text-[#344B36]">{rainfall.peak_rain_date}</p>
                      </div>
                    </div>
                  ) : (
                    <p className="text-[#795B45]">{rainfall?.message || 'Rainfall unavailable.'}</p>
                  )}
                  <p className="text-[11px] text-[#77796F] break-words">
                    {rainfall?.source} • Period: {rainfall?.period || '—'}
                  </p>
                </div>
              </div>

              {/* 4-Panel Visualizations */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                <div className="bg-[#F7F5EC] rounded-2xl p-3.5 border border-[#DCE9D5] space-y-2 min-w-0">
                  <div className="flex flex-wrap items-center justify-between gap-1 text-xs">
                    <span className="font-bold text-[#344B36]">1. Before Sentinel-2 L2A</span>
                    <span className="text-[#795B45] font-semibold">
                      {formatDateTime(activeComp.baseline_date)} ({activeComp.baseline_cloud_pct}% cloud)
                    </span>
                  </div>
                  <img
                    src={activeComp.baseline_image_url}
                    alt="Before Sentinel-2"
                    className="w-full h-56 sm:h-60 object-cover rounded-xl border border-[#A7BE9A]"
                  />
                </div>

                <div className="bg-[#F7F5EC] rounded-2xl p-3.5 border border-[#DCE9D5] space-y-2 min-w-0">
                  <div className="flex flex-wrap items-center justify-between gap-1 text-xs">
                    <span className="font-bold text-[#344B36]">2. After Sentinel-2 L2A</span>
                    <span className="text-[#795B45] font-semibold">
                      {formatDateTime(activeComp.current_date)} ({activeComp.current_cloud_pct}% cloud)
                    </span>
                  </div>
                  <img
                    src={activeComp.current_image_url}
                    alt="After Sentinel-2"
                    className="w-full h-60 object-cover rounded-xl border border-[#A7BE9A]"
                  />
                </div>

                <div className="bg-[#F7F5EC] rounded-2xl p-3.5 border border-[#F5D8C9] space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-[#795B45]">
                      3. Suspicious Steep Bare-Soil Overlay
                    </span>
                    <span className="text-[11px] text-[#77796F]">
                      {activeComp.loss_patches ?? 0} candidate patch(es)
                    </span>
                  </div>
                  <img
                    src={activeComp.overlay_image_url}
                    alt="Landslide overlay"
                    className="w-full h-60 object-cover rounded-xl border border-[#795B45]/30"
                  />
                </div>

                <div className="bg-[#F7F5EC] rounded-2xl p-3.5 border border-[#DCE9D5] space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-[#344B36]">
                      4. Copernicus DEM Slope &amp; Scar Map
                    </span>
                    <span className="text-[11px] text-[#77796F]">
                      Green=gentle • Brown=steep • Red=scar
                    </span>
                  </div>
                  <img
                    src={activeComp.heatmap_image_url}
                    alt="DEM slope map"
                    className="w-full h-60 object-cover rounded-xl border border-[#A7BE9A]"
                  />
                </div>
              </div>

              <div className="rounded-2xl bg-[#DCE9D5]/45 border border-[#A7BE9A] p-4 text-xs text-[#344B36] space-y-1">
                <p className="font-semibold">{activeComp.summary}</p>
                {analysisOut?.algorithm && <p className="text-[#77796F]">{analysisOut.algorithm}</p>}
              </div>

              {/* Officer Review Workflow */}
              <div className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-5 space-y-3">
                <h3 className="text-sm font-bold text-[#795B45] flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4" />
                  Officer Landslide Review &amp; Response Workflow
                </h3>
                <input
                  type="text"
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  placeholder="Enter slope inspection observations, road blockage notes, or rejection reason..."
                  className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3.5 py-2.5 text-xs"
                />
                <div className="flex flex-wrap gap-2.5">
                  <button
                    type="button"
                    disabled={reviewSaving}
                    onClick={() => handleReview(activeComp.id, 'potential_landslide_verified')}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#344B36] text-white text-xs font-semibold hover:bg-[#273A29] transition disabled:opacity-50"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Verify Potential Landslide
                  </button>
                  <button
                    type="button"
                    disabled={reviewSaving}
                    onClick={() => handleReview(activeComp.id, 'responding')}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#A7BE9A] text-[#273A29] text-xs font-semibold hover:bg-[#95ae87] transition disabled:opacity-50"
                  >
                    <Navigation className="w-3.5 h-3.5" />
                    Mark Responding
                  </button>
                  <button
                    type="button"
                    disabled={reviewSaving}
                    onClick={() => handleReview(activeComp.id, 'false_positive')}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#F5D8C9] text-[#795B45] text-xs font-semibold hover:bg-[#ebc3ae] transition disabled:opacity-50"
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    Reject / False Positive
                  </button>
                </div>
              </div>
            </div>
          )}

          {historyList.length > 0 && (
            <div className="bg-white border border-[#DCE9D5] rounded-[24px] p-4 sm:p-6 shadow-card space-y-3 min-w-0">
              <div className="flex items-center gap-2">
                <Satellite className="w-4 h-4 text-[#795B45]" />
                <h2 className="text-base font-bold text-[#795B45]">
                  Stored Landslide Screening History ({historyList.length})
                </h2>
              </div>
              <div className="w-full max-w-full overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-[#DCE9D5] text-[11px] font-bold uppercase text-[#77796F]">
                      <th className="py-2.5 pr-4">Date Window</th>
                      <th className="py-2.5 pr-4">Steep Bare-Soil %</th>
                      <th className="py-2.5 pr-4">Review Status</th>
                      <th className="py-2.5">Reviewer</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F7F5EC]">
                    {historyList.map((item) => {
                      const badge = REVIEW_BADGES[item.review_status] || REVIEW_BADGES.pending_review
                      return (
                        <tr
                          key={item.id}
                          onClick={() =>
                            setAnalysisOut({
                              comparison: item,
                              sector: sectors.find((s) => s.id === item.sector_id),
                            })
                          }
                          className="hover:bg-[#F7F5EC] cursor-pointer transition"
                        >
                          <td className="py-3 pr-4 font-semibold text-[#344B36]">
                            {new Date(item.baseline_date).toLocaleDateString('en-IN')} →{' '}
                            {new Date(item.current_date).toLocaleDateString('en-IN')}
                          </td>
                          <td className="py-3 pr-4 font-bold text-[#795B45]">
                            {item.vegetation_loss_pct ?? '—'}%
                          </td>
                          <td className="py-3 pr-4">
                            <span className={`px-2 py-0.5 rounded-full font-semibold ${badge.cls}`}>
                              {badge.label}
                            </span>
                          </td>
                          <td className="py-3 text-[#77796F]">
                            {item.reviewed_by_name || 'Awaiting review'}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
