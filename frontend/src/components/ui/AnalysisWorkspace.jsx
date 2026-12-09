import React, { useEffect, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  Image as ImageIcon,
  Loader2,
  Send,
  UploadCloud,
} from 'lucide-react'
import {
  CategoryBadge,
  DataSourceBadge,
  ModelNoticeBanner,
  SeverityBadge,
} from './Badges'
import { api } from '../../services/api'

export function AnalysisWorkspace({
  title,
  subtitle,
  bannerTitle,
  bannerMessage,
  dualUpload = false,
  primaryLabel = 'Upload Satellite / Aerial Image',
  secondaryLabel = 'Upload Follow-Up (After) Image',
  endpointFn,
  extraFields = null,
  buildFormDataExtra = null,
  defaultCoords = { lat: 11.2756, lng: 76.2244, location: 'Nilambur North Beat' },
  onIncidentCreated,
}) {
  const [sectors, setSectors] = useState([])
  const [primaryFile, setPrimaryFile] = useState(null)
  const [secondaryFile, setSecondaryFile] = useState(null)
  const [primaryPreview, setPrimaryPreview] = useState('')
  const [secondaryPreview, setSecondaryPreview] = useState('')

  const [incidentTitle, setIncidentTitle] = useState('')
  const [locationName, setLocationName] = useState(defaultCoords.location)
  const [latitude, setLatitude] = useState(String(defaultCoords.lat))
  const [longitude, setLongitude] = useState(String(defaultCoords.lng))
  const [sectorId, setSectorId] = useState('')
  const [notes, setNotes] = useState('')
  const [createAlert, setCreateAlert] = useState(true)

  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)

  useEffect(() => {
    api
      .getSectors()
      .then((list) => {
        setSectors(list)
        if (list.length && !sectorId) {
          setSectorId(String(list[0].id))
        }
      })
      .catch(() => {})
  }, [])

  const handleSectorChange = (val) => {
    setSectorId(val)
    const found = sectors.find((s) => String(s.id) === val)
    if (found) {
      setLocationName(found.name)
      setLatitude(String(found.latitude))
      setLongitude(String(found.longitude))
    }
  }

  const onFilePick = (file, isSecondary = false) => {
    if (!file) return
    const url = URL.createObjectURL(file)
    if (isSecondary) {
      setSecondaryFile(file)
      setSecondaryPreview(url)
    } else {
      setPrimaryFile(file)
      setPrimaryPreview(url)
    }
    setError('')
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!primaryFile) {
      setError('Please select an image file first.')
      return
    }
    if (dualUpload && !secondaryFile) {
      setError('Please upload both Before and After imagery for comparison.')
      return
    }

    setRunning(true)
    setError('')
    try {
      const fd = new FormData()
      if (dualUpload) {
        fd.append('before_file', primaryFile)
        fd.append('after_file', secondaryFile)
      } else {
        fd.append('file', primaryFile)
      }
      fd.append('create_incident', String(createAlert))
      if (incidentTitle.trim()) fd.append('title', incidentTitle.trim())
      fd.append('location_name', locationName)
      fd.append('latitude', latitude)
      fd.append('longitude', longitude)
      if (sectorId) fd.append('sector_id', sectorId)
      fd.append('notes', notes)
      if (buildFormDataExtra) {
        buildFormDataExtra(fd)
      }

      const data = await endpointFn(fd)
      setResult(data)
      if (data.incident && onIncidentCreated) {
        onIncidentCreated(data.incident)
      }
    } catch (err) {
      setError(err.message || 'Analysis failed')
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="w-full max-w-full min-w-0 space-y-6 animate-fade-up">
      <div>
        <h1 className="text-2xl sm:text-3xl font-bold text-[#344B36] font-display">
          {title}
        </h1>
        <p className="text-sm text-[#795B45] mt-1">{subtitle}</p>
      </div>

      <ModelNoticeBanner title={bannerTitle} message={bannerMessage} />

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 min-w-0">
        <form
          onSubmit={handleSubmit}
          className="xl:col-span-5 min-w-0 bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-4 sm:p-6 shadow-card space-y-4"
        >
          <h2 className="text-lg font-bold text-[#344B36]">1. Imagery & Location Input</h2>

          <label className="block cursor-pointer border-2 border-dashed border-[#A7BE9A] hover:border-[#344B36] rounded-2xl p-4 bg-[#F7F5EC]/70 transition text-center">
            <input
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => onFilePick(e.target.files?.[0], false)}
            />
            {primaryPreview ? (
              <img
                src={primaryPreview}
                alt="Preview"
                className="w-full h-40 object-cover rounded-xl mb-2 border border-[#DCE9D5]"
              />
            ) : (
              <div className="py-5 flex flex-col items-center gap-2 text-[#795B45]">
                <UploadCloud className="w-8 h-8 text-[#344B36]" />
                <span className="text-sm font-semibold text-[#344B36]">
                  {primaryLabel}
                </span>
                <span className="text-xs">PNG, JPG, or WEBP up to 15 MB</span>
              </div>
            )}
            {primaryFile && (
              <span className="text-xs font-medium text-[#344B36]">
                Selected: {primaryFile.name}
              </span>
            )}
          </label>

          {dualUpload && (
            <label className="block cursor-pointer border-2 border-dashed border-[#A7BE9A] hover:border-[#344B36] rounded-2xl p-4 bg-[#F7F5EC]/70 transition text-center">
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => onFilePick(e.target.files?.[0], true)}
              />
              {secondaryPreview ? (
                <img
                  src={secondaryPreview}
                  alt="After preview"
                  className="w-full h-40 object-cover rounded-xl mb-2 border border-[#DCE9D5]"
                />
              ) : (
                <div className="py-5 flex flex-col items-center gap-2 text-[#795B45]">
                  <ImageIcon className="w-8 h-8 text-[#795B45]" />
                  <span className="text-sm font-semibold text-[#344B36]">
                    {secondaryLabel}
                  </span>
                  <span className="text-xs">Matched automatically to baseline dimensions</span>
                </div>
              )}
              {secondaryFile && (
                <span className="text-xs font-medium text-[#344B36]">
                  Selected: {secondaryFile.name}
                </span>
              )}
            </label>
          )}

          {extraFields}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Forest Sector
              </label>
              <select
                value={sectorId}
                onChange={(e) => handleSectorChange(e.target.value)}
                className="w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC]/50 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#344B36]"
              >
                {sectors.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code} — {s.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Location / Beat Name
              </label>
              <input
                type="text"
                value={locationName}
                onChange={(e) => setLocationName(e.target.value)}
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#344B36]"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Latitude
              </label>
              <input
                type="number"
                step="0.0001"
                value={latitude}
                onChange={(e) => setLatitude(e.target.value)}
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#344B36]"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Longitude
              </label>
              <input
                type="number"
                step="0.0001"
                value={longitude}
                onChange={(e) => setLongitude(e.target.value)}
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#344B36]"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#344B36] mb-1">
              Incident Title (Optional)
            </label>
            <input
              type="text"
              value={incidentTitle}
              onChange={(e) => setIncidentTitle(e.target.value)}
              placeholder="Auto-generated if left blank"
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#344B36]"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#344B36] mb-1">
              Officer Observation Notes
            </label>
            <textarea
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Weather, sensor context, or patrol details..."
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#344B36]"
            />
          </div>

          <label className="flex items-center gap-2.5 text-sm text-[#344B36] bg-[#DCE9D5]/45 px-3.5 py-2.5 rounded-xl cursor-pointer">
            <input
              type="checkbox"
              checked={createAlert}
              onChange={(e) => setCreateAlert(e.target.checked)}
              className="rounded accent-[#344B36] w-4 h-4"
            />
            <span>Create pending emergency alert in database after analysis</span>
          </label>

          {error && (
            <div className="flex items-center gap-2 text-xs text-[#7E2B19] bg-[#F5D8C9] px-3.5 py-2.5 rounded-xl">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={running}
            className="w-full py-3 rounded-xl bg-[#344B36] hover:bg-[#253727] text-[#F7F5EC] font-semibold text-sm flex items-center justify-center gap-2 shadow-soft disabled:opacity-60 transition"
          >
            {running ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Running OpenCV Analysis...
              </>
            ) : (
              <>
                <Send className="w-4 h-4" />
                Run Detection Analysis
              </>
            )}
          </button>
        </form>

        <div className="xl:col-span-7 min-w-0 bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-4 sm:p-6 shadow-card flex flex-col">
          <h2 className="text-lg font-bold text-[#344B36] mb-4">
            2. Detection Output &amp; Annotated Imagery
          </h2>

          {!result ? (
            <div className="flex-1 min-h-[260px] sm:min-h-[360px] rounded-2xl border border-dashed border-[#A7BE9A] bg-[#F7F5EC]/60 flex flex-col items-center justify-center p-6 sm:p-8 text-center">
              <div className="w-14 h-14 rounded-2xl bg-[#DCE9D5] flex items-center justify-center text-[#344B36] mb-3">
                <UploadCloud className="w-7 h-7" />
              </div>
              <p className="font-semibold text-[#344B36]">
                Upload imagery to run computer vision screening
              </p>
              <p className="text-xs text-[#795B45] max-w-md mt-1.5 leading-relaxed">
                The backend processes your upload using OpenCV spectral and structural metrics,
                generates an annotated output image, and flags detections for officer review.
              </p>
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3 bg-[#F7F5EC] p-4 rounded-2xl border border-[#DCE9D5]">
                <div className="flex flex-wrap items-center gap-2">
                  <CategoryBadge category={result.suggested_category} />
                  <SeverityBadge severity={result.suggested_severity} />
                  <DataSourceBadge isDemo={false} dataSource="uploaded_analysis" />
                </div>
                <div className="text-right">
                  <span className="text-xs text-[#795B45] block">Model Confidence</span>
                  <span className="text-xl font-bold text-[#344B36]">
                    {result.confidence != null ? `${Math.round(result.confidence * 100)}%` : 'N/A'}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <p className="text-xs font-semibold uppercase text-[#795B45] mb-1.5">
                    {dualUpload ? 'Baseline (Before)' : 'Original Input'}
                  </p>
                  <img
                    src={result.original_image_url}
                    alt="Original"
                    className="w-full h-56 object-cover rounded-2xl border border-[#A7BE9A]/50"
                  />
                </div>
                <div>
                  <p className="text-xs font-semibold uppercase text-[#795B45] mb-1.5">
                    Annotated Overlay
                  </p>
                  <img
                    src={result.annotated_image_url}
                    alt="Annotated"
                    className="w-full h-56 object-cover rounded-2xl border border-[#A7BE9A]/50"
                  />
                </div>
              </div>

              <div className="bg-[#DCE9D5]/45 rounded-2xl p-4 border border-[#A7BE9A]">
                <p className="text-sm font-semibold text-[#344B36]">{result.summary}</p>
                <p className="text-xs text-[#795B45] mt-1">{result.model_notice}</p>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {Object.entries(result.metrics || {}).map(([key, val]) => (
                  <div
                    key={key}
                    className="bg-[#F7F5EC] rounded-xl p-3 border border-[#DCE9D5]"
                  >
                    <p className="text-[11px] uppercase font-semibold text-[#795B45] truncate">
                      {key.replace(/_/g, ' ')}
                    </p>
                    <p className="text-base font-bold text-[#344B36] mt-0.5">
                      {String(val)}
                    </p>
                  </div>
                ))}
              </div>

              {result.incident && (
                <div className="flex items-center gap-2.5 bg-[#344B36] text-[#F7F5EC] px-4 py-3 rounded-2xl text-sm">
                  <CheckCircle2 className="w-5 h-5 text-[#DCE9D5] shrink-0" />
                  <span>
                    Saved to Alert Queue as <strong>{result.incident.incident_code}</strong> (Pending Officer Verification).
                  </span>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
