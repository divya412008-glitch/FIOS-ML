import React, { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Cloud,
  Flame,
  Globe,
  Image as ImageIcon,
  KeyRound,
  Loader2,
  RefreshCw,
  Satellite,
  Search,
  Trees,
} from 'lucide-react'
import { api } from '../services/api'
import { DataSourceBadge, ModelNoticeBanner } from '../components/ui/Badges'
import { formatCoords, formatDateTime } from '../utils/formatters'

function toIsoDate(d) {
  return d.toISOString().slice(0, 10)
}

export function ForestMonitoringPage() {
  const [sectors, setSectors] = useState([])
  const [firms, setFirms] = useState(null)
  const [geeStatus, setGeeStatus] = useState(null)
  const [sentinelMeta, setSentinelMeta] = useState(null)
  const [comparisons, setComparisons] = useState([])
  const [firmsTab, setFirmsTab] = useState('live')
  const [syncingFirms, setSyncingFirms] = useState(false)
  const [loadingFirms, setLoadingFirms] = useState(false)

  // Sentinel-2 Real Imagery Explorer state
  const today = new Date()
  const thirtyDaysAgo = new Date(today.getTime() - 30 * 24 * 60 * 60 * 1000)

  const [selectedSectorId, setSelectedSectorId] = useState('')
  const [startDate, setStartDate] = useState(toIsoDate(thirtyDaysAgo))
  const [endDate, setEndDate] = useState(toIsoDate(today))
  const [maxCloud, setMaxCloud] = useState('50')
  const [searchingScenes, setSearchingScenes] = useState(false)
  const [sceneResult, setSceneResult] = useState(null)
  const [activeSceneIdx, setActiveSceneIdx] = useState(0)
  const [sceneError, setSceneError] = useState('')
  const [imgLoading, setImgLoading] = useState(false)
  const [imgError, setImgError] = useState(false)

  const loadAll = async () => {
    setLoadingFirms(true)
    try {
      const [secRes, firmsRes, geeRes, s2Meta, compRes] = await Promise.all([
        api.getSectors(),
        api.getFirmsHotspots(),
        api.getEarthEngineStatus(),
        api.getSentinel2Metadata(),
        api.getSatelliteComparisons().catch(() => []),
      ])
      setSectors(secRes)
      setFirms(firmsRes)
      setGeeStatus(geeRes)
      setSentinelMeta(s2Meta)
      setComparisons(compRes || [])
      if (secRes.length && !selectedSectorId) {
        setSelectedSectorId(String(secRes[0].id))
      }
    } finally {
      setLoadingFirms(false)
    }
  }

  useEffect(() => {
    loadAll()
  }, [])

  const handleFirmsSync = async () => {
    setSyncingFirms(true)
    try {
      const res = await api.syncFirmsNow()
      setFirms(res)
      window.dispatchEvent(new Event('forestvigil:incidents-updated'))
    } finally {
      setSyncingFirms(false)
    }
  }

  const fetchSentinelScenes = async (e) => {
    if (e) e.preventDefault()
    if (!selectedSectorId) return
    setSearchingScenes(true)
    setSceneError('')
    setImgError(false)
    try {
      const res = await api.searchSentinel2Imagery({
        sector_id: Number(selectedSectorId),
        start_date: startDate,
        end_date: endDate,
        max_cloud_cover: Number(maxCloud),
        limit: 8,
      })
      setSceneResult(res)
      setActiveSceneIdx(0)
      if (res.scenes?.length > 0 && res.scenes[0].preview_url) {
        setImgLoading(true)
      }
    } catch (err) {
      setSceneError(err.message || 'Failed to retrieve Sentinel-2 imagery.')
    } finally {
      setSearchingScenes(false)
    }
  }

  useEffect(() => {
    if (selectedSectorId && !sceneResult && !searchingScenes) {
      fetchSentinelScenes()
    }
  }, [selectedSectorId])

  const activeScene = sceneResult?.scenes?.[activeSceneIdx] || null

  return (
    <div className="space-y-6 animate-fade-up">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-[#795B45] font-display">
            Satellite &amp; Sector Monitoring
          </h1>
          <p className="text-sm text-[#77796F] mt-1">
            Retrieve actual Sentinel-2 L2A satellite acquisitions by area and date range alongside FIRMS hotspot telemetry.
          </p>
        </div>
        <button
          onClick={loadAll}
          disabled={loadingFirms}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#344B36] text-[#F7F5EC] text-xs font-semibold hover:bg-[#273A29] transition disabled:opacity-60"
        >
          <RefreshCw className={`w-4 h-4 ${loadingFirms ? 'animate-spin' : ''}`} />
          Refresh Telemetry
        </button>
      </div>

      <ModelNoticeBanner
        tone="warning"
        title="Satellite Revisit & Cloud-Cover Reality"
        message="Optical satellite imagery is NOT continuous live video. Sentinel-2 (~5-day revisit) and Landsat-9 (~16-day revisit) depend on orbital pass schedules and cloud cover. Ground sensors and camera traps bridge gaps between passes."
      />

      {/* Real Sentinel-2 Satellite Imagery Explorer */}
      <div className="bg-white border border-[#DCE9D5] rounded-[24px] p-6 shadow-card space-y-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-2xl bg-[#DCE9D5] text-[#344B36] flex items-center justify-center">
              <Globe className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-[#795B45]">
                Sentinel-2 Satellite Imagery Explorer
              </h2>
              <p className="text-xs text-[#77796F]">
                Queries actual ESA Copernicus Sentinel-2 L2A acquisitions via open STAC catalogs (no fabricated imagery).
              </p>
            </div>
          </div>

          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#DCE9D5] text-[#344B36] border border-[#A7BE9A]">
            <CheckCircle2 className="w-3.5 h-3.5" />
            Actual Satellite Data (Not Demo)
          </span>
        </div>

        {/* Filter Controls */}
        <form
          onSubmit={fetchSentinelScenes}
          className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 xl:grid-cols-12 gap-3 bg-[#F7F5EC] p-4 rounded-2xl border border-[#DCE9D5] min-w-0"
        >
          <div className="sm:col-span-2 lg:col-span-6 xl:col-span-4 min-w-0">
            <label className="block text-[11px] font-bold uppercase text-[#795B45] mb-1">
              Forest Monitoring Area
            </label>
            <select
              value={selectedSectorId}
              onChange={(e) => setSelectedSectorId(e.target.value)}
              className="w-full min-w-0 max-w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36] focus:outline-none focus:ring-2 focus:ring-[#344B36]"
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
                required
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
                required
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
              <option value="30">≤ 30% (Mostly Clear)</option>
              <option value="50">≤ 50% (Moderate)</option>
              <option value="80">≤ 80% (Partly Cloudy)</option>
              <option value="100">≤ 100% (All Passes)</option>
            </select>
          </div>

          <div className="sm:col-span-2 lg:col-span-1 xl:col-span-2 flex items-end min-w-0">
            <button
              type="submit"
              disabled={searchingScenes || !selectedSectorId}
              className="w-full py-2 px-3 rounded-xl bg-[#344B36] hover:bg-[#273A29] text-white text-xs font-semibold flex items-center justify-center gap-1.5 transition disabled:opacity-60"
            >
              {searchingScenes ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  Querying...
                </>
              ) : (
                <>
                  <Search className="w-3.5 h-3.5" />
                  Fetch Imagery
                </>
              )}
            </button>
          </div>
        </form>

        {sceneError && (
          <div className="rounded-2xl bg-[#F5D8C9] border border-[#795B45]/25 px-4 py-3 text-xs font-medium text-[#633B2A] flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{sceneError}</span>
          </div>
        )}

        {searchingScenes && (
          <div className="rounded-2xl border border-dashed border-[#A7BE9A] bg-[#F7F5EC] py-14 flex flex-col items-center justify-center gap-2 text-sm text-[#344B36]">
            <Loader2 className="w-7 h-7 animate-spin text-[#344B36]" />
            <p className="font-semibold">Querying ESA Sentinel-2 L2A STAC Catalog...</p>
            <p className="text-xs text-[#77796F]">Checking orbital passes &amp; cloud cover for selected area</p>
          </div>
        )}

        {!searchingScenes && sceneResult && sceneResult.count === 0 && (
          <div className="rounded-2xl border border-[#F5D8C9] bg-[#F5D8C9]/45 p-6 text-center space-y-2">
            <Cloud className="w-8 h-8 mx-auto text-[#795B45]" />
            <p className="font-bold text-[#344B36]">
              {sceneResult.status === 'external_service_unavailable'
                ? 'External Satellite Service Unreachable'
                : 'No Matching Satellite Imagery Available'}
            </p>
            <p className="text-xs text-[#795B45] max-w-xl mx-auto leading-relaxed">
              {sceneResult.message}
            </p>
          </div>
        )}

        {!searchingScenes && activeScene && (
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 min-w-0">
            {/* Actual Sentinel-2 Image Display */}
            <div className="xl:col-span-7 min-w-0 space-y-3">
              <div className="relative rounded-2xl overflow-hidden border border-[#A7BE9A] bg-[#273A29] min-h-[260px] sm:min-h-[340px] flex items-center justify-center">
                {imgLoading && !imgError && (
                  <div className="absolute inset-0 bg-[#344B36]/80 flex flex-col items-center justify-center text-[#DCE9D5] text-xs gap-2 z-10">
                    <Loader2 className="w-6 h-6 animate-spin" />
                    <span>Loading Sentinel-2 L2A visual preview...</span>
                  </div>
                )}
                {activeScene.preview_url && !imgError ? (
                  <img
                    key={activeScene.scene_id}
                    src={activeScene.preview_url}
                    alt={`Sentinel-2 acquisition ${activeScene.scene_id}`}
                    onLoad={() => setImgLoading(false)}
                    onError={() => {
                      setImgLoading(false)
                      setImgError(true)
                    }}
                    className="w-full max-h-[430px] object-contain"
                  />
                ) : (
                  <div className="p-8 text-center text-[#DCE9D5] space-y-2">
                    <ImageIcon className="w-8 h-8 mx-auto opacity-80" />
                    <p className="text-xs">
                      Preview image could not be loaded from external tile asset for this pass.
                    </p>
                  </div>
                )}

                <div className="absolute top-3 left-3 px-3 py-1 rounded-full bg-[#344B36]/90 text-[#F7F5EC] text-[11px] font-semibold backdrop-blur-xs">
                  {activeScene.data_origin}
                </div>
                {activeScene.cloud_warning && (
                  <div className="absolute top-3 right-3 px-3 py-1 rounded-full bg-[#F5D8C9] text-[#795B45] text-[11px] font-bold">
                    High Cloud Cover ({activeScene.cloud_cover_pct}%)
                  </div>
                )}
              </div>

              {/* Pass Selector Strip */}
              {sceneResult.scenes.length > 1 && (
                <div>
                  <p className="text-xs font-semibold text-[#795B45] mb-2">
                    Available Passes in Window ({sceneResult.scenes.length}) — click to inspect:
                  </p>
                  <div className="flex gap-2 overflow-x-auto pb-1">
                    {sceneResult.scenes.map((sc, idx) => (
                      <button
                        key={sc.scene_id}
                        type="button"
                        onClick={() => {
                          setActiveSceneIdx(idx)
                          setImgError(false)
                          setImgLoading(true)
                        }}
                        className={`px-3 py-2 rounded-xl border text-left shrink-0 transition ${
                          idx === activeSceneIdx
                            ? 'bg-[#344B36] text-white border-[#344B36]'
                            : 'bg-[#F7F5EC] text-[#344B36] border-[#DCE9D5] hover:border-[#A7BE9A]'
                        }`}
                      >
                        <p className="text-[11px] font-bold">
                          {new Date(sc.acquisition_date).toLocaleDateString('en-IN', {
                            day: '2-digit',
                            month: 'short',
                            year: 'numeric',
                          })}
                        </p>
                        <p
                          className={`text-[10px] ${
                            idx === activeSceneIdx ? 'text-[#DCE9D5]' : 'text-[#77796F]'
                          }`}
                        >
                          Cloud: {sc.cloud_cover_pct ?? '—'}% • {sc.platform}
                        </p>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Real Scene Metadata */}
            <div className="xl:col-span-5 min-w-0 bg-[#F7F5EC] border border-[#DCE9D5] rounded-2xl p-5 space-y-4">
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-[#795B45]">
                  Selected Acquisition Metadata
                </span>
                <p className="text-xs font-mono font-bold text-[#344B36] break-all mt-1">
                  {activeScene.scene_id}
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="bg-white rounded-xl p-3 border border-[#DCE9D5]">
                  <p className="text-[10px] font-bold uppercase text-[#77796F]">Acquisition Date</p>
                  <p className="font-bold text-[#344B36] mt-0.5">
                    {formatDateTime(activeScene.acquisition_date)}
                  </p>
                </div>
                <div className="bg-white rounded-xl p-3 border border-[#DCE9D5]">
                  <p className="text-[10px] font-bold uppercase text-[#77796F]">Cloud Cover</p>
                  <p className="font-bold text-[#344B36] mt-0.5">
                    {activeScene.cloud_cover_pct !== null ? `${activeScene.cloud_cover_pct}%` : '—'}
                  </p>
                </div>
                <div className="bg-white rounded-xl p-3 border border-[#DCE9D5]">
                  <p className="text-[10px] font-bold uppercase text-[#77796F]">Platform</p>
                  <p className="font-bold text-[#344B36] mt-0.5 uppercase">
                    {activeScene.platform}
                  </p>
                </div>
                <div className="bg-white rounded-xl p-3 border border-[#DCE9D5]">
                  <p className="text-[10px] font-bold uppercase text-[#77796F]">Resolution</p>
                  <p className="font-bold text-[#344B36] mt-0.5">{activeScene.resolution}</p>
                </div>
                <div className="bg-white rounded-xl p-3 border border-[#DCE9D5]">
                  <p className="text-[10px] font-bold uppercase text-[#77796F]">MGRS Tile / EPSG</p>
                  <p className="font-bold text-[#344B36] mt-0.5">
                    {activeScene.mgrs_tile || '—'} {activeScene.epsg ? `• EPSG:${activeScene.epsg}` : ''}
                  </p>
                </div>
                <div className="bg-white rounded-xl p-3 border border-[#DCE9D5]">
                  <p className="text-[10px] font-bold uppercase text-[#77796F]">Sun Elevation</p>
                  <p className="font-bold text-[#344B36] mt-0.5">
                    {activeScene.sun_elevation !== null ? `${activeScene.sun_elevation}°` : '—'}
                  </p>
                </div>
              </div>

              <div className="bg-white rounded-xl p-3 border border-[#DCE9D5] text-xs space-y-1">
                <p className="text-[10px] font-bold uppercase text-[#77796F]">Data Source &amp; AOI</p>
                <p className="font-semibold text-[#344B36]">{activeScene.source}</p>
                <p className="text-[11px] text-[#77796F]">
                  Sector AOI: {sceneResult.sector.name} ({sceneResult.sector.bbox.join(', ')})
                </p>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Existing Sector Health Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {sectors.map((s) => (
          <div
            key={s.id}
            className="bg-white border border-[#DCE9D5] rounded-3xl p-4 sm:p-6 shadow-card space-y-4 min-w-0"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <span className="text-xs font-mono font-bold text-[#795B45] bg-[#DCE9D5] px-2.5 py-0.5 rounded-md">
                  {s.code}
                </span>
                <h3 className="text-lg font-bold text-[#344B36] mt-1.5 break-words">{s.name}</h3>
                <p className="text-xs text-[#795B45]">{s.division}</p>
              </div>
              <span
                className={`px-3 py-1 rounded-full text-xs font-semibold shrink-0 ${
                  s.imagery_status === 'Available'
                    ? 'bg-[#DCE9D5] text-[#344B36]'
                    : 'bg-[#F5D8C9] text-[#795B45]'
                }`}
              >
                {s.imagery_status}
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 sm:gap-3 text-center">
              <div className="bg-[#F7F5EC] rounded-2xl p-3 border border-[#DCE9D5]">
                <p className="text-[11px] font-semibold text-[#795B45] uppercase">Canopy</p>
                <p className="text-lg font-bold text-[#344B36] mt-0.5 flex items-center justify-center gap-1">
                  <Trees className="w-4 h-4 text-[#A7BE9A]" />
                  {s.canopy_cover_pct}%
                </p>
              </div>
              <div className="bg-[#F7F5EC] rounded-2xl p-3 border border-[#DCE9D5]">
                <p className="text-[11px] font-semibold text-[#795B45] uppercase">Mean NDVI</p>
                <p className="text-lg font-bold text-[#344B36] mt-0.5">{s.ndvi_mean}</p>
              </div>
              <div className="bg-[#F7F5EC] rounded-2xl p-3 border border-[#DCE9D5]">
                <p className="text-[11px] font-semibold text-[#795B45] uppercase">Cloud Cover</p>
                <p className="text-lg font-bold text-[#344B36] mt-0.5 flex items-center justify-center gap-1">
                  <Cloud className="w-4 h-4 text-[#795B45]" />
                  {s.cloud_cover_pct}%
                </p>
              </div>
            </div>

            <div className="text-xs text-[#344B36]/85 space-y-1.5 pt-2 border-t border-[#DCE9D5]">
              <div className="flex flex-wrap justify-between gap-1">
                <span className="text-[#795B45]">Latest Pass ({s.last_satellite_source}):</span>
                <span className="font-semibold">{formatDateTime(s.last_satellite_pass)}</span>
              </div>
              <div className="flex flex-wrap justify-between gap-1">
                <span className="text-[#795B45]">Next Expected Revisit:</span>
                <span className="font-semibold">{formatDateTime(s.next_expected_pass)}</span>
              </div>
              <div className="flex flex-wrap justify-between gap-1">
                <span className="text-[#795B45]">Active Field Nodes:</span>
                <span className="font-semibold">
                  {s.active_camera_traps} Camera Traps • {s.active_sensors} Sensors
                </span>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* NASA FIRMS Feed */}
      <div className="bg-white border border-[#DCE9D5] rounded-3xl p-6 shadow-card space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#F5D8C9] text-[#795B45] flex items-center justify-center">
              <Flame className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-[#795B45]">
                NASA FIRMS VIIRS Fire Monitoring
              </h2>
              <p className="text-xs text-[#77796F]">
                Official NASA FIRMS Area API •{' '}
                {firms?.last_successful_sync
                  ? `Last Successful Sync: ${formatDateTime(firms.last_successful_sync)}`
                  : 'No successful live API sync yet'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`px-3 py-1 rounded-full text-xs font-semibold ${
                firms?.status === 'ok'
                  ? 'bg-[#DCE9D5] text-[#344B36]'
                  : 'bg-[#F5D8C9] text-[#795B45]'
              }`}
            >
              {firms?.status === 'ok'
                ? 'Live API Connected'
                : firms?.status === 'api_key_missing'
                  ? 'API Key Not Configured'
                  : 'API Sync Error'}
            </span>
            <button
              type="button"
              onClick={handleFirmsSync}
              disabled={syncingFirms}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#344B36] text-white text-xs font-semibold hover:bg-[#273A29] transition disabled:opacity-60"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${syncingFirms ? 'animate-spin' : ''}`} />
              {syncingFirms ? 'Syncing FIRMS...' : 'Sync NASA FIRMS'}
            </button>
          </div>
        </div>

        {firms && firms.status !== 'ok' && (
          <div className="rounded-2xl bg-[#F5D8C9]/60 border border-[#795B45]/25 px-4 py-3 text-xs text-[#633B2A] flex items-start gap-2.5">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[#795B45]" />
            <div>
              <p className="font-bold text-[#344B36]">
                {firms.status === 'api_key_missing'
                  ? 'NASA_FIRMS_MAP_KEY Missing in backend/.env'
                  : 'NASA FIRMS Request Failed'}
              </p>
              <p className="mt-0.5 leading-relaxed">{firms.notice}</p>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex gap-1.5 p-1 rounded-xl bg-[#F7F5EC] border border-[#DCE9D5]">
            <button
              type="button"
              onClick={() => setFirmsTab('live')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                firmsTab === 'live'
                  ? 'bg-[#344B36] text-white'
                  : 'text-[#795B45] hover:text-[#344B36]'
              }`}
            >
              Live API Data ({firms?.live_count ?? 0})
            </button>
            <button
              type="button"
              onClick={() => setFirmsTab('history')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                firmsTab === 'history'
                  ? 'bg-[#344B36] text-white'
                  : 'text-[#795B45] hover:text-[#344B36]'
              }`}
            >
              Historical Stored Observations ({firms?.historical_count ?? 0})
            </button>
          </div>
          {firms?.configured_bbox && (
            <span className="text-[11px] font-mono text-[#77796F]">
              AOI BBox: {firms.configured_bbox}
            </span>
          )}
        </div>

        <div className="w-full max-w-full overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-[#DCE9D5] text-[11px] font-bold uppercase text-[#77796F]">
                <th className="py-2.5 pr-4">Observation / Sector</th>
                <th className="py-2.5 pr-4">Satellite / Instrument</th>
                <th className="py-2.5 pr-4">Coordinates</th>
                <th className="py-2.5 pr-4">Bright TI4 (K)</th>
                <th className="py-2.5 pr-4">FRP (MW)</th>
                <th className="py-2.5 pr-4">Confidence</th>
                <th className="py-2.5">Acquired (UTC)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F7F5EC]">
              {(firmsTab === 'live' ? firms?.live_hotspots || [] : firms?.historical_hotspots || []).map((h) => (
                <tr key={h.source_key || h.id}>
                  <td className="py-3 pr-4 font-mono text-xs font-semibold text-[#344B36]">
                    {h.source_key}
                    <span className="block text-[10px] font-sans text-[#77796F]">
                      {h.sector_name} • {h.is_live_latest ? 'Live API Snapshot' : 'Historical DB Record'}
                    </span>
                  </td>
                  <td className="py-3 pr-4 text-xs font-medium text-[#344B36]">
                    <span className="inline-flex items-center gap-1.5">
                      <Satellite className="w-3.5 h-3.5 text-[#795B45]" />
                      {h.satellite || '—'} / {h.instrument || 'VIIRS'}
                    </span>
                  </td>
                  <td className="py-3 pr-4 text-xs text-[#795B45]">
                    {formatCoords(h.latitude, h.longitude)}
                  </td>
                  <td className="py-3 pr-4 font-semibold text-[#344B36]">
                    {h.bright_ti4 !== null && h.bright_ti4 !== undefined ? `${h.bright_ti4} K` : '—'}
                  </td>
                  <td className="py-3 pr-4 text-[#795B45] font-semibold">
                    {h.frp_mw !== null && h.frp_mw !== undefined ? `${h.frp_mw} MW` : '—'}
                  </td>
                  <td className="py-3 pr-4 uppercase text-xs font-bold text-[#344B36]">
                    {h.confidence || '—'}
                  </td>
                  <td className="py-3 text-xs text-[#77796F]">
                    {h.acq_date} {h.acq_time} UTC
                  </td>
                </tr>
              ))}
              {firms &&
                (firmsTab === 'live' ? firms.live_hotspots || [] : firms.historical_hotspots || []).length === 0 && (
                  <tr>
                    <td colSpan={7} className="py-6 text-center text-xs text-[#77796F]">
                      {firmsTab === 'live'
                        ? firms.status === 'ok'
                          ? 'Zero active NASA FIRMS hotspots reported inside configured forest sectors in the latest sync.'
                          : 'No live NASA FIRMS observations available.'
                        : 'No historical NASA FIRMS observations stored yet.'}
                    </td>
                  </tr>
                )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Automated Satellite Change-Detection Queue (Deforestation & Landslide) */}
      <div className="bg-white border border-[#DCE9D5] rounded-3xl p-6 shadow-card space-y-4">
        <div>
          <h2 className="text-lg font-bold text-[#795B45]">
            Automated Bi-Temporal Satellite Comparison Pipeline
          </h2>
          <p className="text-xs text-[#77796F]">
            Automatically pairs clear Sentinel-2 acquisitions from different dates for deforestation &amp; landslide pipelines.
          </p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#DCE9D5] text-[11px] font-bold uppercase text-[#77796F]">
                <th className="py-2.5 pr-4">Task</th>
                <th className="py-2.5 pr-4">Baseline Scene</th>
                <th className="py-2.5 pr-4">Current Scene</th>
                <th className="py-2.5 pr-4">Model Status</th>
                <th className="py-2.5">Summary</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F7F5EC]">
              {comparisons.map((c) => (
                <tr key={c.id}>
                  <td className="py-3 pr-4 font-bold uppercase text-[#344B36]">
                    {c.analysis_task}
                  </td>
                  <td className="py-3 pr-4 font-mono text-[#77796F]">
                    {c.baseline_scene_id}
                  </td>
                  <td className="py-3 pr-4 font-mono text-[#344B36]">
                    {c.current_scene_id}
                  </td>
                  <td className="py-3 pr-4">
                    <span
                      className={`px-2 py-0.5 rounded-full font-semibold ${
                        c.model_configured
                          ? 'bg-[#DCE9D5] text-[#344B36]'
                          : 'bg-[#F5D8C9] text-[#795B45]'
                      }`}
                    >
                      {c.model_configured ? 'Model Ready' : 'Awaiting Trained Weights'}
                    </span>
                  </td>
                  <td className="py-3 text-[#77796F]">{c.summary}</td>
                </tr>
              ))}
              {comparisons.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-[#77796F]">
                    Awaiting two clear Sentinel-2 passes per sector from background sync.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* External API Credentials & Configuration Status */}
      <div className="bg-white border border-[#DCE9D5] rounded-3xl p-6 shadow-card space-y-3">
        <div className="flex items-center gap-2.5">
          <KeyRound className="w-5 h-5 text-[#795B45]" />
          <h2 className="text-lg font-bold text-[#795B45]">
            External Satellite Data Integrations &amp; Credentials
          </h2>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
          <div className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-3.5 space-y-1">
            <p className="font-bold text-[#344B36]">Open Sentinel-2 STAC</p>
            <span className="inline-block px-2 py-0.5 rounded-md bg-[#DCE9D5] text-[#344B36] font-semibold">
              Active (No Key Needed)
            </span>
            <p className="text-[#77796F] pt-1">
              Microsoft Planetary Computer &amp; Element84 Earth Search STAC APIs.
            </p>
          </div>

          <div className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-3.5 space-y-1">
            <p className="font-bold text-[#344B36]">Google Earth Engine</p>
            <span
              className={`inline-block px-2 py-0.5 rounded-md font-semibold ${
                geeStatus?.configured
                  ? 'bg-[#DCE9D5] text-[#344B36]'
                  : 'bg-[#F5D8C9] text-[#795B45]'
              }`}
            >
              {geeStatus?.configured ? 'Configured' : 'Credentials Required'}
            </span>
            <p className="text-[#77796F] pt-1">
              Set <code>GEE_PROJECT_ID</code>, <code>GEE_SERVICE_ACCOUNT</code>, <code>GEE_PRIVATE_KEY_PATH</code> in <code>backend/.env</code>.
            </p>
          </div>

          <div className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-3.5 space-y-1">
            <p className="font-bold text-[#344B36]">Copernicus / Sentinel Hub</p>
            <span
              className={`inline-block px-2 py-0.5 rounded-md font-semibold ${
                sentinelMeta?.copernicus_api_configured
                  ? 'bg-[#DCE9D5] text-[#344B36]'
                  : 'bg-[#F5D8C9] text-[#795B45]'
              }`}
            >
              {sentinelMeta?.copernicus_api_configured ? 'Configured' : 'Optional Credentials'}
            </span>
            <p className="text-[#77796F] pt-1">
              Set <code>SENTINEL_HUB_CLIENT_ID</code> &amp; <code>SENTINEL_HUB_CLIENT_SECRET</code> in <code>backend/.env</code> for private OAuth quotas.
            </p>
          </div>

          <div className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-3.5 space-y-1">
            <p className="font-bold text-[#344B36]">NASA FIRMS Hotspots</p>
            <span
              className={`inline-block px-2 py-0.5 rounded-md font-semibold ${
                firms && !firms.is_demo
                  ? 'bg-[#DCE9D5] text-[#344B36]'
                  : 'bg-[#F5D8C9] text-[#795B45]'
              }`}
            >
              {firms && !firms.is_demo ? 'Live Key Active' : 'Demo Fallback (Key Needed)'}
            </span>
            <p className="text-[#77796F] pt-1">
              Set <code>NASA_FIRMS_MAP_KEY</code> in <code>backend/.env</code> for live VIIRS active fire hotspots.
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
