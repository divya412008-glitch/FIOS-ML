import React, { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  GitCompare,
  Loader2,
  Satellite,
  ShieldAlert,
  Trees,
  XCircle,
} from 'lucide-react'
import { AnalysisWorkspace } from '../components/ui/AnalysisWorkspace'
import { ModelNoticeBanner } from '../components/ui/Badges'
import { api } from '../services/api'
import { formatDateTime } from '../utils/formatters'

function isoDate(d) {
  return d.toISOString().slice(0, 10)
}

const REVIEW_BADGES = {
  pending_review: { label: 'Pending Officer Review', cls: 'bg-[#F5D8C9] text-[#795B45]' },
  potential_deforestation_verified: {
    label: 'Verified Potential Deforestation',
    cls: 'bg-[#DCE9D5] text-[#344B36]',
  },
  escalated_field_check: {
    label: 'Escalated for Field Check',
    cls: 'bg-[#A7BE9A]/45 text-[#273A29]',
  },
  false_positive: {
    label: 'False Positive (Cloud / Seasonal)',
    cls: 'bg-[#EFEFE9] text-[#77796F]',
  },
}

export function DeforestationPage() {
  const [modeTab, setModeTab] = useState('sentinel2')

  // Sentinel-2 NDVI comparison state
  const today = new Date()
  const ninetyDaysAgo = new Date(today.getTime() - 90 * 24 * 60 * 60 * 1000)

  const [sectors, setSectors] = useState([])
  const [sectorId, setSectorId] = useState('')
  const [startDate, setStartDate] = useState(isoDate(ninetyDaysAgo))
  const [endDate, setEndDate] = useState(isoDate(today))
  const [maxCloud, setMaxCloud] = useState('30')

  const [candidates, setCandidates] = useState([])
  const [loadingCandidates, setLoadingCandidates] = useState(false)
  const [baselineSceneId, setBaselineSceneId] = useState('')
  const [currentSceneId, setCurrentSceneId] = useState('')
  const [createAlert, setCreateAlert] = useState(false)

  const [comparing, setComparing] = useState(false)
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
      setHistoryList((compRes || []).filter((c) => c.analysis_task === 'deforestation' && c.overlay_image_url))
      if (secRes?.length && !sectorId) {
        setSectorId(String(secRes[0].id))
      }
    } catch {
      // handled in UI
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
      const res = await api.getDeforestationCandidates({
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
      setError(err.message || 'Could not retrieve Sentinel-2 scene candidates.')
    } finally {
      setLoadingCandidates(false)
    }
  }

  useEffect(() => {
    if (sectorId) {
      loadCandidates(sectorId)
    }
  }, [sectorId])

  const handleRunComparison = async (e) => {
    e.preventDefault()
    if (!sectorId) return
    setComparing(true)
    setError('')
    try {
      const res = await api.compareDeforestationScenes({
        sector_id: Number(sectorId),
        baseline_scene_id: baselineSceneId || null,
        current_scene_id: currentSceneId || null,
        start_date: startDate,
        end_date: endDate,
        max_cloud_cover: Number(maxCloud),
        create_incident_for_review: createAlert,
      })
      setAnalysisOut(res)
      const compRes = await api.getSatelliteComparisons().catch(() => [])
      setHistoryList((compRes || []).filter((c) => c.analysis_task === 'deforestation' && c.overlay_image_url))
      if (createAlert) {
        window.dispatchEvent(new Event('forestvigil:incidents-updated'))
      }
    } catch (err) {
      setError(err.message || 'Sentinel-2 comparison failed.')
    } finally {
      setComparing(false)
    }
  }

  const handleReview = async (comparisonId, statusVal) => {
    setReviewSaving(true)
    setError('')
    try {
      const updated = await api.reviewDeforestationComparison(comparisonId, {
        review_status: statusVal,
        review_notes: reviewNotes || `Officer marked as ${statusVal.replace(/_/g, ' ')}.`,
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

  return (
    <div className="w-full max-w-full min-w-0 space-y-6 animate-fade-up">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl sm:text-3xl font-bold text-[#795B45] font-display">
            Potential Deforestation Detection
          </h1>
          <p className="text-sm text-[#77796F] mt-1">
            Compare genuine ESA Sentinel-2 L2A acquisitions across two dates using real Band 8/Band 4 NDVI change analysis.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 p-1 rounded-2xl bg-white border border-[#DCE9D5] self-start sm:self-auto">
          <button
            type="button"
            onClick={() => setModeTab('sentinel2')}
            className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition ${
              modeTab === 'sentinel2'
                ? 'bg-[#344B36] text-white'
                : 'text-[#795B45] hover:text-[#344B36]'
            }`}
          >
            Sentinel-2 L2A NDVI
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
            Manual Dual Upload
          </button>
        </div>
      </div>

      {modeTab === 'upload' ? (
        <AnalysisWorkspace
          title="Manual Canopy Pair Comparison"
          subtitle="Upload custom baseline and follow-up aerial/satellite captures for Excess Greenness diff."
          bannerTitle="ChangeUNet Bi-Temporal Canopy Segmentation (Dual-Image Upload)"
          bannerMessage="Runs the trained 6-channel ChangeUNet model on uploaded Before and After imagery (falling back to OpenCV ExG if weights are unavailable). Potential AI detections require officer verification."
          dualUpload
          primaryLabel="Upload Baseline (Before) Canopy Image"
          secondaryLabel="Upload Recent (After) Canopy Image"
          endpointFn={api.analyzeDeforestation}
          defaultCoords={{
            lat: 10.3985,
            lng: 76.7892,
            location: 'Parambikulam East Corridor, Beat 3',
          }}
          onIncidentCreated={() =>
            window.dispatchEvent(new Event('forestvigil:incidents-updated'))
          }
        />
      ) : (
        <div className="space-y-6">
          <ModelNoticeBanner
            tone="warning"
            title="Potential Vegetation Loss Screening — Officer Verification Required"
            message="Uses genuine Sentinel-2 L2A Band 8 (NIR) and Band 4 (Red) NDVI comparison over the exact same sector bounding box. Trained U-Net / Siamese CNN weights are not configured yet. Highlighted areas indicate potential vegetation loss (which can also reflect seasonal phenology, agriculture, or cloud shadows) — NOT confirmed illegal tree cutting."
          />

          {/* Sector & Two-Date Scene Selector */}
          <form
            onSubmit={handleRunComparison}
            className="bg-white border border-[#DCE9D5] rounded-[24px] p-4 sm:p-6 shadow-card space-y-4 min-w-0"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 xl:grid-cols-12 gap-3 min-w-0">
              <div className="sm:col-span-2 lg:col-span-6 xl:col-span-4 min-w-0">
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
                  Max Cloud Cover
                </label>
                <select
                  value={maxCloud}
                  onChange={(e) => setMaxCloud(e.target.value)}
                  className="w-full min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
                >
                  <option value="15">≤ 15% (Clear)</option>
                  <option value="30">≤ 30% (Good)</option>
                  <option value="50">≤ 50% (Moderate)</option>
                  <option value="80">≤ 80% (Cloudy)</option>
                </select>
              </div>

              <div className="sm:col-span-2 lg:col-span-1 xl:col-span-2 flex items-end min-w-0">
                <button
                  type="button"
                  onClick={() => loadCandidates()}
                  disabled={loadingCandidates || !sectorId}
                  className="w-full py-2 px-3 rounded-xl bg-[#DCE9D5] hover:bg-[#c8dec0] text-[#344B36] text-xs font-semibold transition disabled:opacity-60"
                >
                  {loadingCandidates ? 'Loading...' : 'Find Clear Passes'}
                </button>
              </div>
            </div>

            {/* Scene Pair Dropdowns */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
              <div>
                <label className="block text-[11px] font-bold uppercase text-[#795B45] mb-1">
                  Baseline Sentinel-2 Image (Earlier Date)
                </label>
                <select
                  value={baselineSceneId}
                  onChange={(e) => setBaselineSceneId(e.target.value)}
                  className="w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC]/60 px-3 py-2 text-xs text-[#344B36]"
                >
                  {candidates.length === 0 && (
                    <option value="">No clear passes loaded for current filter</option>
                  )}
                  {candidates.map((c) => (
                    <option key={c.scene_id} value={c.scene_id}>
                      {c.acq_day} • Cloud {c.cloud_cover_pct}% • {c.scene_id.slice(0, 28)}...
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-bold uppercase text-[#795B45] mb-1">
                  Follow-Up Sentinel-2 Image (Later Date)
                </label>
                <select
                  value={currentSceneId}
                  onChange={(e) => setCurrentSceneId(e.target.value)}
                  className="w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC]/60 px-3 py-2 text-xs text-[#344B36]"
                >
                  {candidates.length === 0 && (
                    <option value="">No clear passes loaded for current filter</option>
                  )}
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
                <span>Also create pending alert in Emergency Queue for officer review</span>
              </label>

              <button
                type="submit"
                disabled={comparing || !sectorId}
                className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-[#344B36] hover:bg-[#273A29] text-white text-xs font-semibold shadow-soft transition disabled:opacity-60"
              >
                {comparing ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Downloading &amp; Computing NDVI...
                  </>
                ) : (
                  <>
                    <GitCompare className="w-4 h-4" />
                    Run Sentinel-2 NDVI Comparison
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

          {/* Side-by-Side Visual Output + Change Overlay + Officer Review */}
          {activeComp && (
            <div className="bg-white border border-[#DCE9D5] rounded-[24px] p-6 shadow-card space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#F7F5EC] pb-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2 mb-1">
                    <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-[#DCE9D5] text-[#344B36]">
                      Potential Deforestation Screening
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
                    {analysisOut?.sector?.name || 'Sector'} • Sentinel-2 Bi-Temporal Analysis
                  </h2>
                  <p className="text-xs text-[#77796F]">
                    {activeComp.source_provider} • Method: {activeComp.method} • Trained DL Model:{' '}
                    {activeComp.model_configured ? 'Yes' : 'Not Configured (NDVI Baseline Active)'}
                  </p>
                </div>

                <div className="text-right">
                  <p className="text-[11px] uppercase font-bold text-[#77796F]">
                    Potential Vegetation Loss
                  </p>
                  <p className="font-display text-3xl font-bold text-[#795B45]">
                    {activeComp.vegetation_loss_pct ?? 0}%
                  </p>
                </div>
              </div>

              {/* Quantitative Metrics */}
              <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-5 gap-3 text-xs">
                <div className="bg-[#F7F5EC] rounded-2xl p-3 border border-[#DCE9D5]">
                  <p className="text-[10px] font-bold uppercase text-[#77796F]">Mean NDVI (Before)</p>
                  <p className="text-lg font-bold text-[#344B36] mt-0.5">
                    {activeComp.mean_ndvi_before ?? '—'}
                  </p>
                </div>
                <div className="bg-[#F7F5EC] rounded-2xl p-3 border border-[#DCE9D5]">
                  <p className="text-[10px] font-bold uppercase text-[#77796F]">Mean NDVI (After)</p>
                  <p className="text-lg font-bold text-[#344B36] mt-0.5">
                    {activeComp.mean_ndvi_after ?? '—'}
                  </p>
                </div>
                <div className="bg-[#F7F5EC] rounded-2xl p-3 border border-[#DCE9D5]">
                  <p className="text-[10px] font-bold uppercase text-[#77796F]">Flagged Patches</p>
                  <p className="text-lg font-bold text-[#795B45] mt-0.5">
                    {activeComp.loss_patches ?? 0}
                  </p>
                </div>
                <div className="bg-[#F7F5EC] rounded-2xl p-3 border border-[#DCE9D5]">
                  <p className="text-[10px] font-bold uppercase text-[#77796F]">Baseline Cloud</p>
                  <p className="text-lg font-bold text-[#344B36] mt-0.5">
                    {activeComp.baseline_cloud_pct ?? '—'}%
                  </p>
                </div>
                <div className="bg-[#F7F5EC] rounded-2xl p-3 border border-[#DCE9D5]">
                  <p className="text-[10px] font-bold uppercase text-[#77796F]">Follow-Up Cloud</p>
                  <p className="text-lg font-bold text-[#344B36] mt-0.5">
                    {activeComp.current_cloud_pct ?? '—'}%
                  </p>
                </div>
              </div>

              {/* Side-by-Side + Change Overlay + NDVI Delta Heatmap */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                <div className="bg-[#F7F5EC] rounded-2xl p-3.5 border border-[#DCE9D5] space-y-2 min-w-0">
                  <div className="flex flex-wrap items-center justify-between gap-1 text-xs">
                    <span className="font-bold text-[#344B36]">1. Baseline Sentinel-2 L2A (Before)</span>
                    <span className="text-[#795B45] font-semibold">
                      {formatDateTime(activeComp.baseline_date)}
                    </span>
                  </div>
                  <img
                    src={activeComp.baseline_image_url}
                    alt="Baseline Sentinel-2"
                    className="w-full h-56 sm:h-64 object-cover rounded-xl border border-[#A7BE9A]"
                  />
                  <p className="text-[10px] font-mono text-[#77796F] truncate">
                    Scene: {activeComp.baseline_scene_id}
                  </p>
                </div>

                <div className="bg-[#F7F5EC] rounded-2xl p-3.5 border border-[#DCE9D5] space-y-2 min-w-0">
                  <div className="flex flex-wrap items-center justify-between gap-1 text-xs">
                    <span className="font-bold text-[#344B36]">2. Follow-Up Sentinel-2 L2A (After)</span>
                    <span className="text-[#795B45] font-semibold">
                      {formatDateTime(activeComp.current_date)}
                    </span>
                  </div>
                  <img
                    src={activeComp.current_image_url}
                    alt="Current Sentinel-2"
                    className="w-full h-56 sm:h-64 object-cover rounded-xl border border-[#A7BE9A]"
                  />
                  <p className="text-[10px] font-mono text-[#77796F] truncate">
                    Scene: {activeComp.current_scene_id}
                  </p>
                </div>

                <div className="bg-[#F7F5EC] rounded-2xl p-3.5 border border-[#F5D8C9] space-y-2 min-w-0">
                  <div className="flex flex-wrap items-center justify-between gap-1 text-xs">
                    <span className="font-bold text-[#795B45]">
                      3. Potential Vegetation Loss Overlay
                    </span>
                    <span className="text-[11px] text-[#77796F]">NDVI drop ≥ 0.18 highlighted</span>
                  </div>
                  <img
                    src={activeComp.overlay_image_url}
                    alt="Vegetation loss overlay"
                    className="w-full h-56 sm:h-64 object-cover rounded-xl border border-[#795B45]/30"
                  />
                </div>

                <div className="bg-[#F7F5EC] rounded-2xl p-3.5 border border-[#DCE9D5] space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-[#344B36]">4. NDVI Change Heatmap</span>
                    <span className="text-[11px] text-[#77796F]">
                      Green = stable • Terracotta = loss
                    </span>
                  </div>
                  <img
                    src={activeComp.heatmap_image_url}
                    alt="NDVI change heatmap"
                    className="w-full h-64 object-cover rounded-xl border border-[#A7BE9A]"
                  />
                </div>
              </div>

              <div className="rounded-2xl bg-[#DCE9D5]/45 border border-[#A7BE9A] p-4 text-xs text-[#344B36] space-y-1">
                <p className="font-semibold">{activeComp.summary}</p>
                {analysisOut?.algorithm && (
                  <p className="text-[#77796F]">{analysisOut.algorithm}</p>
                )}
              </div>

              {/* Officer Review Workflow */}
              <div className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-5 space-y-3">
                <h3 className="text-sm font-bold text-[#795B45] flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4" />
                  Forest Officer Review &amp; Verification Workflow
                </h3>
                <input
                  type="text"
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  placeholder="Enter ground-truth notes, patrol beat observations, or seasonal/cloud remark..."
                  className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3.5 py-2.5 text-xs"
                />
                <div className="flex flex-wrap gap-2.5">
                  <button
                    type="button"
                    disabled={reviewSaving}
                    onClick={() => handleReview(activeComp.id, 'potential_deforestation_verified')}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#344B36] text-white text-xs font-semibold hover:bg-[#273A29] transition disabled:opacity-50"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Verify Potential Deforestation
                  </button>
                  <button
                    type="button"
                    disabled={reviewSaving}
                    onClick={() => handleReview(activeComp.id, 'escalated_field_check')}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#A7BE9A] text-[#273A29] text-xs font-semibold hover:bg-[#95ae87] transition disabled:opacity-50"
                  >
                    <Trees className="w-3.5 h-3.5" />
                    Escalate for Field Check
                  </button>
                  <button
                    type="button"
                    disabled={reviewSaving}
                    onClick={() => handleReview(activeComp.id, 'false_positive')}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#F5D8C9] text-[#795B45] text-xs font-semibold hover:bg-[#ebc3ae] transition disabled:opacity-50"
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    False Positive (Cloud / Seasonal)
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Stored Sentinel-2 Deforestation Comparisons */}
          {historyList.length > 0 && (
            <div className="bg-white border border-[#DCE9D5] rounded-[24px] p-4 sm:p-6 shadow-card space-y-3 min-w-0">
              <div className="flex items-center gap-2">
                <Satellite className="w-4 h-4 text-[#795B45]" />
                <h2 className="text-base font-bold text-[#795B45]">
                  Stored Sentinel-2 Deforestation Analyses ({historyList.length})
                </h2>
              </div>
              <div className="w-full max-w-full overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-[#DCE9D5] text-[11px] font-bold uppercase text-[#77796F]">
                      <th className="py-2.5 pr-4">Date Window</th>
                      <th className="py-2.5 pr-4">NDVI Change</th>
                      <th className="py-2.5 pr-4">Veg Loss %</th>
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
                          <td className="py-3 pr-4 text-[#77796F]">
                            {item.mean_ndvi_before ?? '—'} → {item.mean_ndvi_after ?? '—'}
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
