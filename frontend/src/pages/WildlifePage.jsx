import React, { useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  Battery,
  Camera,
  CheckCircle2,
  Cpu,
  FileWarning,
  HeartPulse,
  Loader2,
  MapPin,
  PawPrint,
  Radio,
  ShieldAlert,
  UploadCloud,
  XCircle,
} from 'lucide-react'
import { ProtectedImage } from '../components/ui/ProtectedImage'
import { DataSourceBadge, ModelNoticeBanner, StatusBadge } from '../components/ui/Badges'
import { useAuth } from '../context/AuthContext'
import { api } from '../services/api'
import { formatCoords, formatDateTime, parseMetadata } from '../utils/formatters'

const POTENTIAL_DETECTION_LABEL = 'Potential AI Detection – Pending Officer Verification'
const AUTHORIZED_REVIEW_ROLES = new Set(['admin', 'senior_ranger', 'officer'])
const BOX_PALETTE = ['#344B36', '#795B45', '#2E6F40', '#9E5A3E', '#4F6D48']

function parseSubDetections(sub) {
  if (Array.isArray(sub?.detections) && sub.detections.length > 0) {
    return sub.detections
  }
  const parsed = parseMetadata(sub?.detections_json)
  return Array.isArray(parsed) ? parsed : []
}

function formatSpeciesLabel(det) {
  if (!det) return 'Unknown'
  if (det.role === 'human_presence') return 'Person / Vehicle (Officer Review)'
  const raw = det.raw_label || det.detected_class || det.category || 'wildlife'
  return String(raw)
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase())
}

function getVerificationBannerLabel(sub) {
  if (!sub) return POTENTIAL_DETECTION_LABEL
  if (sub.review_status && sub.review_status !== 'pending') {
    return `Officer Reviewed (${sub.review_status.toUpperCase()})`
  }
  if (sub.source_type === 'manual_field_report' && parseSubDetections(sub).length === 0) {
    return 'Manual Field Report – Pending Officer Verification'
  }
  return POTENTIAL_DETECTION_LABEL
}

function WildlifeDetectionOverlay({ src, alt, detections = [], showOverlay = true }) {
  const [dims, setDims] = useState(null)

  useEffect(() => {
    setDims(null)
  }, [src])

  return (
    <div className="relative w-full overflow-hidden rounded-2xl border border-[#A7BE9A] bg-[#1E2B1F]">
      <ProtectedImage
        src={src}
        alt={alt}
        className="w-full h-auto block"
        onImageLoad={(loaded) => setDims(loaded)}
      />
      {showOverlay && dims?.naturalWidth > 0 && dims?.naturalHeight > 0 && detections.length > 0 && (
        <div className="absolute inset-0 pointer-events-none">
          {detections.map((det, idx) => {
            const box = det.bbox_xyxy
            if (!Array.isArray(box) || box.length < 4) return null
            const x1 = Math.max(0, Math.min(dims.naturalWidth, Number(box[0])))
            const y1 = Math.max(0, Math.min(dims.naturalHeight, Number(box[1])))
            const x2 = Math.max(x1, Math.min(dims.naturalWidth, Number(box[2])))
            const y2 = Math.max(y1, Math.min(dims.naturalHeight, Number(box[3])))
            const leftPct = (x1 / dims.naturalWidth) * 100
            const topPct = (y1 / dims.naturalHeight) * 100
            const widthPct = ((x2 - x1) / dims.naturalWidth) * 100
            const heightPct = ((y2 - y1) / dims.naturalHeight) * 100
            if (widthPct <= 0 || heightPct <= 0) return null

            const color = det.role === 'human_presence' ? '#795B45' : BOX_PALETTE[idx % BOX_PALETTE.length]
            const pct = det.confidence != null ? `${(Number(det.confidence) * 100).toFixed(1)}%` : ''
            const placeLabelInside = topPct < 8
            const alignRight = leftPct > 60

            return (
              <div
                key={`${idx}-${det.raw_label || det.category}`}
                className="absolute border-2 rounded-sm"
                style={{
                  left: `${leftPct}%`,
                  top: `${topPct}%`,
                  width: `${widthPct}%`,
                  height: `${heightPct}%`,
                  borderColor: color,
                }}
              >
                <span
                  className={`absolute px-1.5 py-0.5 text-[10px] sm:text-[11px] font-bold text-white rounded shadow-sm max-w-[180px] truncate ${
                    placeLabelInside ? 'top-0.5' : '-top-5'
                  } ${alignRight ? 'right-0' : 'left-0'}`}
                  style={{ backgroundColor: color }}
                >
                  #{idx + 1} {formatSpeciesLabel(det)} {pct}
                </span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

const SPECIES_OPTIONS = [
  { value: '', label: 'Select species category (optional)...' },
  { value: 'elephant', label: 'Elephant (Elephas maximus)' },
  { value: 'deer', label: 'Deer (Sambar / Chital / Barking Deer)' },
  { value: 'leopard', label: 'Leopard (Panthera pardus)' },
  { value: 'tiger', label: 'Tiger (Panthera tigris)' },
  { value: 'gaur', label: 'Indian Gaur' },
  { value: 'wild_boar', label: 'Wild Boar' },
  { value: 'sloth_bear', label: 'Sloth Bear' },
  { value: 'primate', label: 'Primate / Macaque / Langur' },
  { value: 'bird', label: 'Forest Bird' },
  { value: 'other_animal', label: 'Other Wild Animal' },
]

export function WildlifePage() {
  const { user } = useAuth()
  const canVerify = AUTHORIZED_REVIEW_ROLES.has((user?.role || '').toLowerCase())

  const [activeTab, setActiveTab] = useState('camera_trap')
  const [statusInfo, setStatusInfo] = useState(null)
  const [traps, setTraps] = useState([])
  const [submissions, setSubmissions] = useState([])
  const [loading, setLoading] = useState(true)

  // Tab 1: Camera-Trap Upload & AI Detection State
  const [trapFile, setTrapFile] = useState(null)
  const [trapPreview, setTrapPreview] = useState('')
  const [stationCode, setStationCode] = useState('CT-WYD-04')
  const [captureKind, setCaptureKind] = useState('wildlife_sighting')
  const [speciesHint, setSpeciesHint] = useState('')
  const [trapNotes, setTrapNotes] = useState('')
  const [confidenceThreshold, setConfidenceThreshold] = useState('0.40')
  const [createTrapIncident, setCreateTrapIncident] = useState(false)
  const [uploadingTrap, setUploadingTrap] = useState(false)
  const [trapError, setTrapError] = useState('')
  const [latestResult, setLatestResult] = useState(null)
  const [overlayMode, setOverlayMode] = useState('coordinates')
  const [inlineNotes, setInlineNotes] = useState('')
  const [inlineSaving, setInlineSaving] = useState(false)
  const [inlineFeedback, setInlineFeedback] = useState('')

  // Tab 2A: Manual Injured Animal Report State
  const [injTitle, setInjTitle] = useState('')
  const [injSpeciesCat, setInjSpeciesCat] = useState('elephant')
  const [injSpeciesDetail, setInjSpeciesDetail] = useState('')
  const [injSeverity, setInjSeverity] = useState('critical')
  const [injLocation, setInjLocation] = useState('Karimala Waterhole Trail, Parambikulam')
  const [injLat, setInjLat] = useState('10.4012')
  const [injLng, setInjLng] = useState('76.7840')
  const [injNotes, setInjNotes] = useState('')
  const [injImmediate, setInjImmediate] = useState(true)
  const [injFile, setInjFile] = useState(null)
  const [submittingInjury, setSubmittingInjury] = useState(false)
  const [injSuccess, setInjSuccess] = useState('')
  const [injError, setInjError] = useState('')

  // Tab 2B: Manual Suspicious Hunting Activity Report State
  const [huntTitle, setHuntTitle] = useState('')
  const [huntLocation, setHuntLocation] = useState('Karulai Ridge Restricted Beat 07')
  const [huntLat, setHuntLat] = useState('11.2810')
  const [huntLng, setHuntLng] = useState('76.2389')
  const [huntSeverity, setHuntSeverity] = useState('high')
  const [huntNotes, setHuntNotes] = useState('')
  const [huntFile, setHuntFile] = useState(null)
  const [submittingHunt, setSubmittingHunt] = useState(false)
  const [huntSuccess, setHuntSuccess] = useState('')
  const [huntError, setHuntError] = useState('')

  // Tab 3: Queue Filters & Review Panel
  const [sourceFilter, setSourceFilter] = useState('all')
  const [kindFilter, setKindFilter] = useState('all')
  const [selectedSub, setSelectedSub] = useState(null)
  const [reviewNotes, setReviewNotes] = useState('')
  const [assignedUnit, setAssignedUnit] = useState('')
  const [reviewSpecies, setReviewSpecies] = useState('')
  const [reviewImmediate, setReviewImmediate] = useState(false)
  const [savingReview, setSavingReview] = useState(false)
  const [reviewFeedback, setReviewFeedback] = useState('')

  const loadAll = async () => {
    try {
      const [stRes, trapRes, subRes] = await Promise.all([
        api.getWildlifeStatus().catch(() => null),
        api.getCameraTraps().catch(() => []),
        api.getCameraTrapSubmissions().catch(() => []),
      ])
      if (stRes) {
        setStatusInfo(stRes)
        if (stRes.confidence_threshold != null) {
          setConfidenceThreshold(Number(stRes.confidence_threshold).toFixed(2))
        }
      }
      setTraps(trapRes || [])
      setSubmissions(subRes || [])
      if (trapRes?.length && !stationCode) {
        setStationCode(trapRes[0].station_code)
      }
      if (subRes?.length && !selectedSub) {
        setSelectedSub(subRes[0])
      }
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadAll()
  }, [])

  const selectedStation = useMemo(
    () => traps.find((t) => t.station_code === stationCode) || null,
    [traps, stationCode]
  )

  const filteredSubmissions = useMemo(() => {
    return submissions.filter((s) => {
      if (sourceFilter === 'camera_trap' && !s.source_type?.startsWith('camera_trap')) return false
      if (sourceFilter === 'manual_field_report' && s.source_type !== 'manual_field_report') return false
      if (kindFilter !== 'all' && s.submission_kind !== kindFilter) return false
      return true
    })
  }, [submissions, sourceFilter, kindFilter])

  const handleTrapFilePick = (file) => {
    if (!file) return
    setTrapFile(file)
    setTrapPreview(URL.createObjectURL(file))
    setTrapError('')
    setInlineFeedback('')
  }

  const handleCameraTrapUpload = async (e) => {
    e.preventDefault()
    if (!trapFile) {
      setTrapError('Please select a camera-trap image file first.')
      return
    }
    setUploadingTrap(true)
    setTrapError('')
    setInlineFeedback('')
    setLatestResult(null)
    try {
      const fd = new FormData()
      fd.append('file', trapFile)
      fd.append('station_code', stationCode)
      fd.append('officer_notes', trapNotes)
      if (confidenceThreshold) {
        fd.append('confidence_threshold', confidenceThreshold)
      }

      let created
      if (!createTrapIncident && captureKind === 'wildlife_sighting') {
        created = await api.detectWildlifeCameraTrap(fd)
      } else {
        fd.append('submission_kind', captureKind)
        if (speciesHint) fd.append('species_hint', speciesHint)
        fd.append('create_incident', String(createTrapIncident))
        created = await api.uploadWildlifeCameraTrap(fd)
      }

      setLatestResult(created)
      setOverlayMode('coordinates')
      setSelectedSub(created)
      setTrapNotes('')
      setInlineNotes('')
      await loadAll()
      window.dispatchEvent(new Event('forestvigil:incidents-updated'))
    } catch (err) {
      setTrapError(err.message || 'Camera-trap detection upload failed.')
    } finally {
      setUploadingTrap(false)
    }
  }

  const handleInlineVerification = async (submissionId, newStatus) => {
    if (!submissionId || !canVerify) return
    setInlineSaving(true)
    setInlineFeedback('')
    try {
      const updated = await api.reviewWildlifeSubmission(submissionId, {
        review_status: newStatus,
        review_notes: inlineNotes.trim(),
      })
      setLatestResult(updated)
      setSelectedSub(updated)
      setInlineNotes('')
      setInlineFeedback(
        newStatus === 'verified'
          ? 'Detection verified by officer. Record promoted for incident tracking.'
          : 'Detection marked as rejected (false alarm). No verified incident created.'
      )
      await loadAll()
      window.dispatchEvent(new Event('forestvigil:incidents-updated'))
    } catch (err) {
      setInlineFeedback(err.message || 'Could not update officer verification status.')
    } finally {
      setInlineSaving(false)
    }
  }

  const handleInjurySubmit = async (e) => {
    e.preventDefault()
    if (!injTitle.trim() || !injNotes.trim()) return
    setSubmittingInjury(true)
    setInjError('')
    setInjSuccess('')
    try {
      const fd = new FormData()
      fd.append('report_type', 'injured_animal')
      fd.append('title', injTitle.trim())
      if (injSpeciesCat) fd.append('species_category', injSpeciesCat)
      fd.append('species_detail', injSpeciesDetail)
      fd.append('severity', injSeverity)
      fd.append('latitude', injLat)
      fd.append('longitude', injLng)
      fd.append('location_name', injLocation)
      fd.append('evidence_notes', injNotes)
      fd.append('station_code', stationCode)
      fd.append('requires_immediate_attention', String(injImmediate))
      if (injFile) fd.append('file', injFile)

      const created = await api.submitManualWildlifeReport(fd)
      setInjTitle('')
      setInjSpeciesDetail('')
      setInjNotes('')
      setInjFile(null)
      setSelectedSub(created)
      setInjSuccess('Injured wildlife report logged for veterinary triage and officer verification.')
      await loadAll()
      window.dispatchEvent(new Event('forestvigil:incidents-updated'))
    } catch (err) {
      setInjError(err.message || 'Could not save injured animal report.')
    } finally {
      setSubmittingInjury(false)
    }
  }

  const handleHuntingSubmit = async (e) => {
    e.preventDefault()
    if (!huntTitle.trim() || !huntNotes.trim()) return
    setSubmittingHunt(true)
    setHuntError('')
    setHuntSuccess('')
    try {
      const fd = new FormData()
      fd.append('report_type', 'suspicious_hunting')
      fd.append('title', huntTitle.trim())
      fd.append('severity', huntSeverity)
      fd.append('latitude', huntLat)
      fd.append('longitude', huntLng)
      fd.append('location_name', huntLocation)
      fd.append('evidence_notes', huntNotes)
      fd.append('station_code', stationCode)
      if (huntFile) fd.append('file', huntFile)

      const created = await api.submitManualWildlifeReport(fd)
      setHuntTitle('')
      setHuntNotes('')
      setHuntFile(null)
      setSelectedSub(created)
      setHuntSuccess('Suspicious hunting activity report queued for officer verification.')
      await loadAll()
      window.dispatchEvent(new Event('forestvigil:incidents-updated'))
    } catch (err) {
      setHuntError(err.message || 'Could not save suspicious hunting report.')
    } finally {
      setSubmittingHunt(false)
    }
  }

  const handleReviewAction = async (newStatus) => {
    if (!selectedSub) return
    setSavingReview(true)
    setReviewFeedback('')
    try {
      const updated = await api.reviewWildlifeSubmission(selectedSub.id, {
        review_status: newStatus,
        review_notes: reviewNotes.trim(),
        assigned_unit: assignedUnit,
        species_category: reviewSpecies || undefined,
        requires_immediate_attention:
          selectedSub.submission_kind === 'injured_animal' ? reviewImmediate : false,
      })
      setSelectedSub(updated)
      if (latestResult?.id === updated.id) setLatestResult(updated)
      setReviewNotes('')
      setReviewFeedback(
        selectedSub.submission_kind === 'injured_animal' &&
          (newStatus === 'verified' || newStatus === 'responding')
          ? `Status updated to ${newStatus}. Emergency veterinary alert dispatched.`
          : `Report status updated to ${newStatus} and synced to Incidents & Map.`
      )
      await loadAll()
      window.dispatchEvent(new Event('forestvigil:incidents-updated'))
    } catch (err) {
      setReviewFeedback(err.message || 'Review update failed.')
    } finally {
      setSavingReview(false)
    }
  }

  const renderDetectionsList = (sub) => {
    const dets = parseSubDetections(sub)
    if (dets.length === 0) return null
    return (
      <div className="space-y-2 pt-1">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-[#795B45]">
          Detected Objects ({dets.length})
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {dets.map((d, idx) => (
            <div
              key={idx}
              className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-[#DCE9D5]/65 border border-[#A7BE9A] text-xs min-w-0"
            >
              <div className="min-w-0">
                <p className="font-bold text-[#344B36] truncate">
                  #{idx + 1} {formatSpeciesLabel(d)}
                </p>
                {Array.isArray(d.bbox_xyxy) && d.bbox_xyxy.length === 4 && (
                  <p className="text-[10px] font-mono text-[#77796F] truncate">
                    bbox: [{d.bbox_xyxy.map((v) => Math.round(v)).join(', ')}]
                  </p>
                )}
              </div>
              <span className="shrink-0 font-mono font-bold px-2 py-0.5 rounded-md bg-white text-[#344B36] border border-[#A7BE9A]">
                {d.confidence != null ? `${(Number(d.confidence) * 100).toFixed(1)}%` : 'N/A'}
              </span>
            </div>
          ))}
        </div>
      </div>
    )
  }

  const yoloConfigured = Boolean(statusInfo?.yolo_configured)
  const latestDetections = parseSubDetections(latestResult)
  const latestZeroDetections = Boolean(
    latestResult?.yolo_configured &&
      latestResult?.model_status === 'INFERENCE_COMPLETED' &&
      latestDetections.length === 0
  )
  const latestModelUnavailable = Boolean(
    latestResult && (!latestResult.yolo_configured || latestResult.model_status === 'MODEL_NOT_CONFIGURED')
  )
  const prototypeClasses = statusInfo?.supported_prototype_classes || [
    'deer',
    'wild_boar',
    'asian_elephant',
    'leopard',
    'tiger',
  ]

  return (
    <div className="w-full max-w-full min-w-0 space-y-6 animate-fade-up">
      {/* Header + Navigation Tabs */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl sm:text-3xl font-bold text-[#344B36] font-display flex items-center gap-2.5">
            <PawPrint className="w-7 h-7 text-[#795B45] shrink-0" />
            <span className="break-words">Wildlife Monitoring &amp; Animal Emergency Detection</span>
          </h1>
          <p className="text-sm text-[#795B45] mt-1">
            Protected camera-trap uploads, extensible YOLOv8 species detection, veterinary injury triage, and officer verification.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 p-1 rounded-2xl bg-white border border-[#DCE9D5] self-start lg:self-auto">
          {[
            { id: 'camera_trap', label: 'Camera-Trap Upload' },
            { id: 'reports', label: 'Injury & Hunting Reports' },
            { id: 'review_queue', label: `Review Queue (${submissions.length})` },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition ${
                activeTab === tab.id
                  ? 'bg-[#344B36] text-white'
                  : 'text-[#795B45] hover:text-[#344B36]'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Model Configuration & Safeguard Banner */}
      <ModelNoticeBanner
        tone={yoloConfigured ? 'info' : 'warning'}
        title={
          yoloConfigured
            ? `YOLOv8 Wildlife Prototype Active (${statusInfo?.model_status}) — Officer Verification Required`
            : 'Model Status: MODEL_NOT_CONFIGURED — Manual Reporting & Officer Triage Active'
        }
        message={
          yoloConfigured
            ? `Research prototype (${statusInfo?.weights_file || 'best.pt'}, threshold ${Number(statusInfo?.confidence_threshold ?? 0.4).toFixed(2)}, configurable & non-calibrated). Limited Leopard coverage (20 imgs), lower Deer recall in dark/occluded frames, and Gaur/Sloth Bear unsupported. AI detections never create verified incidents, claim injury, or infer poaching.`
            : 'No trained wildlife YOLO weights or runtime are configured. Camera-trap images are stored securely for authenticated officers without fabricating animal classifications, injuries, or confidence scores.'
        }
      />

      {/* Supported Categories Strip */}
      <div className="bg-white/90 border border-[#DCE9D5] rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <span className="font-semibold text-[#795B45] flex items-center gap-1.5">
            <Cpu className="w-4 h-4 text-[#344B36] shrink-0" />
            {yoloConfigured ? 'Prototype Supported Classes:' : 'Target Wildlife Scope:'}
          </span>
          {prototypeClasses.map((sp) => (
            <span
              key={sp}
              className="px-2.5 py-0.5 rounded-full bg-[#DCE9D5]/70 text-[#344B36] font-semibold capitalize"
            >
              {String(sp).replace(/[_-]+/g, ' ')}
            </span>
          ))}
          <span className="text-[11px] text-[#77796F]">
            (Gaur &amp; Sloth Bear unsupported in prototype)
          </span>
        </div>
        <span className="font-mono text-[11px] px-2.5 py-1 rounded-lg bg-[#F5D8C9] text-[#795B45] font-bold">
          {statusInfo?.model_status || 'MODEL_NOT_CONFIGURED'}
        </span>
      </div>

      {/* TAB 1: Camera-Trap Image Upload & Detection */}
      {activeTab === 'camera_trap' && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 min-w-0">
          <form
            onSubmit={handleCameraTrapUpload}
            className="xl:col-span-5 min-w-0 bg-white border border-[#DCE9D5] rounded-3xl p-5 sm:p-6 shadow-card space-y-4"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-[#344B36] flex items-center gap-2">
                <Camera className="w-5 h-5 text-[#795B45]" />
                1. Upload Camera-Trap Image
              </h2>
              <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-[#DCE9D5] text-[#344B36]">
                Protected Storage
              </span>
            </div>

            <label className="block cursor-pointer border-2 border-dashed border-[#A7BE9A] hover:border-[#344B36] rounded-2xl p-4 bg-[#F7F5EC]/75 transition text-center">
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={(e) => handleTrapFilePick(e.target.files?.[0])}
              />
              {trapPreview ? (
                <img
                  src={trapPreview}
                  alt="Selected camera trap"
                  className="w-full h-44 object-cover rounded-xl mb-2 border border-[#DCE9D5]"
                />
              ) : (
                <div className="py-6 flex flex-col items-center gap-2 text-[#795B45]">
                  <UploadCloud className="w-8 h-8 text-[#344B36]" />
                  <p className="text-sm font-semibold text-[#344B36]">
                    Click to select camera-trap image
                  </p>
                  <p className="text-xs opacity-75">JPG, PNG, or WEBP • Authenticated officer access only</p>
                </div>
              )}
              {trapFile && (
                <p className="text-xs font-mono text-[#344B36] truncate">{trapFile.name}</p>
              )}
            </label>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-[#344B36] mb-1">
                  Camera-Trap Station
                </label>
                <select
                  value={stationCode}
                  onChange={(e) => setStationCode(e.target.value)}
                  className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
                >
                  {traps.map((t) => (
                    <option key={t.id} value={t.station_code}>
                      {t.station_code} — {t.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#344B36] mb-1">
                  Capture Triage Context
                </label>
                <select
                  value={captureKind}
                  onChange={(e) => setCaptureKind(e.target.value)}
                  className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
                >
                  <option value="wildlife_sighting">Wildlife Sighting</option>
                  <option value="injured_animal">Possible Injured Animal</option>
                  <option value="suspicious_hunting">Suspicious Activity (Review)</option>
                </select>
              </div>
            </div>

            {selectedStation && (
              <p className="text-xs text-[#795B45] bg-[#F7F5EC] px-3 py-2 rounded-xl flex items-center gap-1.5">
                <MapPin className="w-3.5 h-3.5 shrink-0" />
                {selectedStation.name} • {formatCoords(selectedStation.latitude, selectedStation.longitude)}
              </p>
            )}

            <div>
              <div className="flex items-center justify-between gap-2 mb-1">
                <label className="block text-xs font-semibold text-[#344B36]">
                  Confidence Threshold (Configurable, Not Calibrated)
                </label>
                <span className="text-xs font-mono font-bold text-[#344B36]">
                  {Number(confidenceThreshold || 0.4).toFixed(2)}
                </span>
              </div>
              <input
                type="range"
                min="0.10"
                max="0.95"
                step="0.05"
                value={confidenceThreshold}
                onChange={(e) => setConfidenceThreshold(e.target.value)}
                className="w-full accent-[#344B36]"
              />
            </div>

            {(createTrapIncident || captureKind !== 'wildlife_sighting') && (
              <div>
                <label className="block text-xs font-semibold text-[#344B36] mb-1">
                  Officer Observed Category (Optional)
                </label>
                <select
                  value={speciesHint}
                  onChange={(e) => setSpeciesHint(e.target.value)}
                  className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs text-[#344B36]"
                >
                  {SPECIES_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Officer Observation Notes
              </label>
              <textarea
                rows={2}
                value={trapNotes}
                onChange={(e) => setTrapNotes(e.target.value)}
                placeholder="Describe movement direction, herd size, visible distress, or equipment spotted..."
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs"
              />
            </div>

            <label className="flex items-center gap-2 text-xs font-semibold text-[#344B36] cursor-pointer">
              <input
                type="checkbox"
                checked={createTrapIncident}
                onChange={(e) => setCreateTrapIncident(e.target.checked)}
                className="accent-[#344B36]"
              />
              Also queue as pending record in Incidents &amp; Map (default keeps AI separate until verified)
            </label>

            {trapError && (
              <div className="text-xs text-[#7E2B19] bg-[#F5D8C9] px-3 py-2.5 rounded-xl border border-[#795B45]/30 flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>{trapError}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={uploadingTrap}
              className="w-full py-2.5 rounded-xl bg-[#344B36] hover:bg-[#273A29] text-white text-sm font-semibold flex items-center justify-center gap-2 disabled:opacity-50 transition"
            >
              {uploadingTrap ? <Loader2 className="w-4 h-4 animate-spin" /> : <Camera className="w-4 h-4" />}
              {uploadingTrap ? 'Analyzing Camera-Trap Image...' : 'Upload & Run AI Detection'}
            </button>
          </form>

          {/* Latest Protected Capture Result */}
          <div className="xl:col-span-7 min-w-0 bg-white border border-[#DCE9D5] rounded-3xl p-5 sm:p-6 shadow-card space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-lg font-bold text-[#795B45]">
                2. Capture Evidence &amp; Model Output
              </h2>
              {latestResult && (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] px-2.5 py-1 rounded-lg bg-[#F5D8C9] text-[#795B45] font-bold">
                    {getVerificationBannerLabel(latestResult)}
                  </span>
                  <span className="text-xs font-mono px-2.5 py-1 rounded-lg bg-[#DCE9D5] text-[#344B36] font-semibold">
                    {latestResult.model_status}
                  </span>
                </div>
              )}
            </div>

            {uploadingTrap ? (
              <div className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-10 text-center space-y-2.5 text-[#344B36]">
                <Loader2 className="w-8 h-8 mx-auto animate-spin text-[#344B36]" />
                <p className="text-sm font-semibold">Running YOLOv8 Wildlife Prototype Inference...</p>
                <p className="text-xs text-[#795B45]">
                  Validating image security, computing detections, and preparing scaled bounding-box overlays.
                </p>
              </div>
            ) : !latestResult ? (
              <div className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-10 text-center space-y-2 text-[#795B45]">
                <PawPrint className="w-8 h-8 mx-auto text-[#A7BE9A]" />
                <p className="text-sm font-semibold text-[#344B36]">
                  Upload a camera-trap frame to view evidence and YOLO detection output
                </p>
                <p className="text-xs">
                  Every AI prediction is tagged &ldquo;{POTENTIAL_DETECTION_LABEL}&rdquo; and never becomes a verified incident automatically.
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-xs font-semibold text-[#795B45] uppercase">
                      Camera-Trap Evidence &amp; Scaled Bounding Boxes
                    </p>
                    {latestResult.annotated_file_path && (
                      <div className="flex gap-1 p-0.5 rounded-lg bg-[#F7F5EC] border border-[#DCE9D5] text-[11px]">
                        <button
                          type="button"
                          onClick={() => setOverlayMode('coordinates')}
                          className={`px-2 py-1 rounded-md font-semibold transition ${
                            overlayMode === 'coordinates'
                              ? 'bg-[#344B36] text-white'
                              : 'text-[#795B45]'
                          }`}
                        >
                          Interactive Boxes ({latestDetections.length})
                        </button>
                        <button
                          type="button"
                          onClick={() => setOverlayMode('annotated')}
                          className={`px-2 py-1 rounded-md font-semibold transition ${
                            overlayMode === 'annotated'
                              ? 'bg-[#344B36] text-white'
                              : 'text-[#795B45]'
                          }`}
                        >
                          Server Annotated
                        </button>
                      </div>
                    )}
                  </div>

                  {overlayMode === 'annotated' && latestResult.annotated_file_path ? (
                    <div className="relative w-full overflow-hidden rounded-2xl border border-[#A7BE9A] bg-[#1E2B1F]">
                      <ProtectedImage
                        src={latestResult.annotated_file_path}
                        alt="Server annotated YOLO detections"
                        className="w-full h-auto block"
                      />
                    </div>
                  ) : (
                    <WildlifeDetectionOverlay
                      src={latestResult.file_path}
                      alt={latestResult.filename}
                      detections={latestDetections}
                      showOverlay={true}
                    />
                  )}
                </div>

                {latestModelUnavailable && (
                  <div className="rounded-2xl bg-[#F5D8C9]/70 border border-[#795B45]/30 p-3.5 text-xs text-[#5D412E] flex items-start gap-2.5">
                    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[#795B45]" />
                    <div>
                      <p className="font-bold text-[#344B36]">Model Unavailable (MODEL_NOT_CONFIGURED)</p>
                      <p className="mt-0.5">
                        Trained wildlife weights or ML runtime are currently unavailable. Evidence was stored securely with zero fabricated detections or confidence values.
                      </p>
                    </div>
                  </div>
                )}

                {latestZeroDetections && (
                  <div className="rounded-2xl bg-[#DCE9D5]/55 border border-[#A7BE9A] p-3.5 text-xs text-[#344B36] flex items-start gap-2.5">
                    <Cpu className="w-4 h-4 shrink-0 mt-0.5 text-[#344B36]" />
                    <div>
                      <p className="font-bold">No Animals Detected Above Threshold</p>
                      <p className="mt-0.5 text-[#536854]">
                        YOLOv8 completed analysis and found 0 wildlife subjects above the selected confidence threshold. Please inspect manually (Deer recall may be lower in dark or occluded frames).
                      </p>
                    </div>
                  </div>
                )}

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-[#F7F5EC] rounded-2xl p-4 border border-[#DCE9D5] text-xs">
                  <div className="min-w-0">
                    <p className="text-[#795B45] font-semibold">Primary AI Detection</p>
                    <p className="text-sm font-bold text-[#344B36] mt-0.5 capitalize break-words">
                      {latestDetections.length > 0
                        ? formatSpeciesLabel(latestDetections[0])
                        : latestModelUnavailable
                          ? 'Model Unavailable'
                          : 'No Animals Detected'}
                    </p>
                  </div>
                  <div className="min-w-0">
                    <p className="text-[#795B45] font-semibold">Top Confidence</p>
                    <p className="text-sm font-bold text-[#344B36] mt-0.5">
                      {latestResult.confidence != null
                        ? `${(Number(latestResult.confidence) * 100).toFixed(1)}%`
                        : 'N/A'}
                    </p>
                  </div>
                  <div className="min-w-0">
                    <p className="text-[#795B45] font-semibold">Location</p>
                    <p className="font-bold text-[#344B36] mt-0.5 truncate">
                      {latestResult.location_name || stationCode}
                    </p>
                    <p className="text-[11px] text-[#77796F]">
                      {formatCoords(latestResult.latitude, latestResult.longitude)}
                    </p>
                  </div>
                  <div className="min-w-0">
                    <p className="text-[#795B45] font-semibold">Timestamp &amp; Status</p>
                    <p className="font-bold text-[#344B36] mt-0.5">
                      {formatDateTime(latestResult.captured_at)}
                    </p>
                    <div className="mt-1 flex flex-wrap gap-1">
                      <StatusBadge status={latestResult.review_status || 'pending'} />
                      <DataSourceBadge dataSource={latestResult.source_type} />
                    </div>
                  </div>
                </div>

                {renderDetectionsList(latestResult)}

                <div className="rounded-2xl bg-[#DCE9D5]/45 border border-[#A7BE9A] p-3.5 text-xs text-[#344B36]">
                  {latestResult.summary}
                </div>

                {/* Officer Verification Panel for Latest AI Result */}
                <div className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="text-xs font-bold text-[#344B36]">
                        Forest Officer Verification Required
                      </p>
                      <p className="text-[11px] text-[#795B45]">
                        {getVerificationBannerLabel(latestResult)}
                        {latestResult.incident_id ? ` • Linked Incident #${latestResult.incident_id}` : ' • Not yet promoted to verified incident'}
                      </p>
                    </div>
                    <StatusBadge status={latestResult.review_status || 'pending'} />
                  </div>

                  {canVerify ? (
                    <div className="space-y-2.5">
                      <input
                        type="text"
                        value={inlineNotes}
                        onChange={(e) => setInlineNotes(e.target.value)}
                        placeholder="Optional officer verification remarks..."
                        className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs"
                      />
                      {inlineFeedback && (
                        <p className="text-xs font-semibold bg-[#DCE9D5] text-[#344B36] px-3 py-2 rounded-xl">
                          {inlineFeedback}
                        </p>
                      )}
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        <button
                          type="button"
                          disabled={inlineSaving}
                          onClick={() => handleInlineVerification(latestResult.id, 'verified')}
                          className="py-2.5 min-h-[42px] rounded-xl bg-[#344B36] hover:bg-[#253727] text-white text-xs font-semibold flex items-center justify-center gap-1.5 disabled:opacity-50"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                          {inlineSaving ? 'Saving...' : 'Verify Detection'}
                        </button>
                        <button
                          type="button"
                          disabled={inlineSaving}
                          onClick={() => handleInlineVerification(latestResult.id, 'rejected')}
                          className="py-2.5 min-h-[42px] rounded-xl bg-[#F5D8C9] hover:bg-[#ebc3ae] text-[#795B45] text-xs font-semibold flex items-center justify-center gap-1.5 disabled:opacity-50"
                        >
                          <XCircle className="w-3.5 h-3.5 shrink-0" />
                          Reject Detection
                        </button>
                      </div>
                    </div>
                  ) : (
                    <p className="text-xs text-[#795B45] bg-[#F5D8C9]/60 px-3 py-2 rounded-xl">
                      Read-only mode: Officer role (`admin`, `senior_ranger`, or `officer`) is required to verify or reject AI detections.
                    </p>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: Manual Injured Animal & Suspicious Hunting Reports */}
      {activeTab === 'reports' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Injured Animal Workflow */}
          <form
            onSubmit={handleInjurySubmit}
            className="bg-white border border-[#DCE9D5] rounded-3xl p-6 shadow-card space-y-3.5"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-[#795B45] flex items-center gap-2">
                <HeartPulse className="w-5 h-5 text-[#8A5743]" />
                Injured Animal Emergency Report
              </h2>
              <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-[#F5D8C9] text-[#673E2E]">
                Manual Field Report
              </span>
            </div>
            <p className="text-xs text-[#77796F]">
              Report injured wildlife observed on camera traps or beat patrols. Object detection never claims injury automatically; verified high-priority reports trigger emergency veterinary alerts.
            </p>

            <input
              required
              type="text"
              value={injTitle}
              onChange={(e) => setInjTitle(e.target.value)}
              placeholder="Title (e.g., Injured Elephant calf limping near waterhole)"
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm"
            />

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <select
                value={injSpeciesCat}
                onChange={(e) => setInjSpeciesCat(e.target.value)}
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
              >
                {SPECIES_OPTIONS.filter((o) => o.value).map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
              <select
                value={injSeverity}
                onChange={(e) => setInjSeverity(e.target.value)}
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
              >
                <option value="critical">Severity: Critical</option>
                <option value="high">Severity: High</option>
                <option value="medium">Severity: Medium</option>
              </select>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <input
                type="text"
                value={injSpeciesDetail}
                onChange={(e) => setInjSpeciesDetail(e.target.value)}
                placeholder="Age / count / details"
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs"
              />
              <input
                type="number"
                step="0.0001"
                value={injLat}
                onChange={(e) => setInjLat(e.target.value)}
                placeholder="Latitude"
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs"
              />
              <input
                type="number"
                step="0.0001"
                value={injLng}
                onChange={(e) => setInjLng(e.target.value)}
                placeholder="Longitude"
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs"
              />
            </div>

            <input
              required
              type="text"
              value={injLocation}
              onChange={(e) => setInjLocation(e.target.value)}
              placeholder="Location / Forest Beat"
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs"
            />

            <textarea
              required
              rows={3}
              value={injNotes}
              onChange={(e) => setInjNotes(e.target.value)}
              placeholder="Visible injury symptoms (e.g., snare wire on hind leg, bleeding, unable to bear weight)..."
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs"
            />

            <div>
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Optional Evidence Photo (Protected Storage)
              </label>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => setInjFile(e.target.files?.[0] || null)}
                className="w-full text-xs text-[#795B45]"
              />
            </div>

            <label className="flex items-center gap-2 text-xs font-semibold text-[#795B45] cursor-pointer">
              <input
                type="checkbox"
                checked={injImmediate}
                onChange={(e) => setInjImmediate(e.target.checked)}
                className="accent-[#795B45]"
              />
              Requires immediate veterinary attention (triggers urgent emergency alert on verification)
            </label>

            {injError && <p className="text-xs text-[#7E2B19] bg-[#F5D8C9] px-3 py-2 rounded-xl">{injError}</p>}
            {injSuccess && (
              <p className="text-xs text-[#344B36] bg-[#DCE9D5] px-3 py-2 rounded-xl flex items-center gap-1.5 font-semibold">
                <CheckCircle2 className="w-4 h-4 shrink-0" /> {injSuccess}
              </p>
            )}

            <button
              type="submit"
              disabled={submittingInjury}
              className="w-full py-2.5 rounded-xl bg-[#795B45] hover:bg-[#5E4533] text-white text-xs font-semibold flex items-center justify-center gap-2 transition"
            >
              <HeartPulse className="w-4 h-4" />
              {submittingInjury ? 'Submitting Report...' : 'Submit Injured Animal Report'}
            </button>
          </form>

          {/* Suspicious Hunting Activity Workflow */}
          <form
            onSubmit={handleHuntingSubmit}
            className="bg-white border border-[#DCE9D5] rounded-3xl p-6 shadow-card space-y-3.5"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-[#344B36] flex items-center gap-2">
                <ShieldAlert className="w-5 h-5 text-[#795B45]" />
                Suspicious Hunting Activity Report
              </h2>
              <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-[#DCE9D5] text-[#344B36]">
                Officer Verification Required
              </span>
            </div>
            <div className="rounded-xl bg-[#F7F5EC] border border-[#DCE9D5] p-3 text-xs text-[#795B45] flex items-start gap-2">
              <FileWarning className="w-4 h-4 shrink-0 mt-0.5 text-[#795B45]" />
              <span>
                Neutral reporting policy: ForestVigil AI never labels a person as a poacher based solely on an image. Log snares, weapons, restricted-zone entry, or sensor triggers for beat verification.
              </span>
            </div>

            <input
              required
              type="text"
              value={huntTitle}
              onChange={(e) => setHuntTitle(e.target.value)}
              placeholder="Title (e.g., Wire snare & unauthorized night entry near salt lick)"
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-sm"
            />

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <select
                value={huntSeverity}
                onChange={(e) => setHuntSeverity(e.target.value)}
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs font-semibold text-[#344B36]"
              >
                <option value="critical">Severity: Critical</option>
                <option value="high">Severity: High</option>
                <option value="medium">Severity: Medium</option>
              </select>
              <input
                type="number"
                step="0.0001"
                value={huntLat}
                onChange={(e) => setHuntLat(e.target.value)}
                placeholder="Latitude"
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs"
              />
              <input
                type="number"
                step="0.0001"
                value={huntLng}
                onChange={(e) => setHuntLng(e.target.value)}
                placeholder="Longitude"
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs"
              />
            </div>

            <input
              required
              type="text"
              value={huntLocation}
              onChange={(e) => setHuntLocation(e.target.value)}
              placeholder="Location / Compartment"
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs"
            />

            <textarea
              required
              rows={3}
              value={huntNotes}
              onChange={(e) => setHuntNotes(e.target.value)}
              placeholder="Evidence description (traps/snares found, acoustic alert, patrol observation)..."
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs"
            />

            <div>
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Optional Evidence Photo (Protected Storage)
              </label>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => setHuntFile(e.target.files?.[0] || null)}
                className="w-full text-xs text-[#795B45]"
              />
            </div>

            {huntError && <p className="text-xs text-[#7E2B19] bg-[#F5D8C9] px-3 py-2 rounded-xl">{huntError}</p>}
            {huntSuccess && (
              <p className="text-xs text-[#344B36] bg-[#DCE9D5] px-3 py-2 rounded-xl flex items-center gap-1.5 font-semibold">
                <CheckCircle2 className="w-4 h-4 shrink-0" /> {huntSuccess}
              </p>
            )}

            <button
              type="submit"
              disabled={submittingHunt}
              className="w-full py-2.5 rounded-xl bg-[#344B36] hover:bg-[#273A29] text-white text-xs font-semibold flex items-center justify-center gap-2 transition"
            >
              <ShieldAlert className="w-4 h-4" />
              {submittingHunt ? 'Logging Suspicious Activity...' : 'Submit Suspicious Hunting Report'}
            </button>
          </form>
        </div>
      )}

      {/* TAB 3: Observations, Field Reports & Officer Review Queue */}
      {activeTab === 'review_queue' && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 min-w-0">
          <div className="xl:col-span-7 min-w-0 bg-white border border-[#DCE9D5] rounded-3xl p-5 sm:p-6 shadow-card space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold text-[#344B36]">
                  Wildlife Observations &amp; Field Reports
                </h2>
                <p className="text-xs text-[#77796F]">
                  Camera-trap captures and manual officer reports are tracked distinctly with audit history.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <select
                  value={sourceFilter}
                  onChange={(e) => setSourceFilter(e.target.value)}
                  className="rounded-xl border border-[#A7BE9A] bg-[#F7F5EC] px-2.5 py-1.5 text-xs font-semibold text-[#344B36]"
                >
                  <option value="all">All Sources</option>
                  <option value="camera_trap">Camera-Trap Only</option>
                  <option value="manual_field_report">Manual Reports Only</option>
                </select>
                <select
                  value={kindFilter}
                  onChange={(e) => setKindFilter(e.target.value)}
                  className="rounded-xl border border-[#A7BE9A] bg-[#F7F5EC] px-2.5 py-1.5 text-xs font-semibold text-[#344B36]"
                >
                  <option value="all">All Types</option>
                  <option value="wildlife_sighting">Wildlife Sighting</option>
                  <option value="injured_animal">Injured Animal</option>
                  <option value="suspicious_hunting">Suspicious Hunting</option>
                </select>
              </div>
            </div>

            {loading ? (
              <p className="text-xs text-[#77796F] py-6">Loading wildlife records...</p>
            ) : filteredSubmissions.length === 0 ? (
              <p className="text-xs text-[#77796F] py-6">
                No records match the current filter. Upload a camera-trap capture or submit a manual field report.
              </p>
            ) : (
              <div className="space-y-3 max-h-[540px] overflow-y-auto pr-1">
                {filteredSubmissions.map((sub) => (
                  <div
                    key={sub.id}
                    onClick={() => {
                      setSelectedSub(sub)
                      setReviewSpecies(sub.species_category || '')
                      setReviewImmediate(sub.submission_kind === 'injured_animal')
                      setReviewFeedback('')
                    }}
                    className={`flex gap-3 p-3.5 rounded-2xl border cursor-pointer transition ${
                      selectedSub?.id === sub.id
                        ? 'bg-[#DCE9D5]/45 border-[#344B36]'
                        : 'bg-[#F7F5EC] border-[#DCE9D5] hover:border-[#A7BE9A]'
                    }`}
                  >
                    {sub.file_path ? (
                      <ProtectedImage
                        src={sub.file_path}
                        alt={sub.filename}
                        className="w-20 h-20 object-cover rounded-xl border border-[#A7BE9A] shrink-0"
                      />
                    ) : (
                      <div className="w-20 h-20 rounded-xl bg-[#DCE9D5]/60 flex items-center justify-center text-[11px] font-semibold text-[#344B36] shrink-0">
                        No Photo
                      </div>
                    )}
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <StatusBadge status={sub.review_status || 'pending'} />
                        <DataSourceBadge dataSource={sub.source_type} />
                        <span className="text-[11px] px-2 py-0.5 rounded-md bg-white border border-[#DCE9D5] font-semibold text-[#795B45] capitalize">
                          {sub.submission_kind?.replace('_', ' ')}
                        </span>
                      </div>
                      <p className="text-xs font-bold text-[#344B36] truncate">
                        {sub.detected_species
                          ? `YOLO: ${sub.detected_species} (${Math.round((sub.confidence || 0) * 100)}%)`
                          : sub.species_category
                            ? `Category: ${sub.species_category}`
                            : sub.filename}
                        {' • '}
                        {sub.location_name || 'Camera-Trap Station'}
                      </p>
                      <p className="text-[11px] text-[#77796F] line-clamp-2">{sub.summary}</p>
                      <p className="text-[11px] text-[#795B45]">{formatDateTime(sub.captured_at)}</p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Officer Review Panel */}
          <div className="xl:col-span-5 min-w-0 bg-white border border-[#DCE9D5] rounded-3xl p-5 sm:p-6 shadow-card space-y-4">
            <h2 className="text-lg font-bold text-[#795B45]">Officer Review &amp; Dispatch</h2>

            {!selectedSub ? (
              <p className="text-xs text-[#77796F] py-6">
                Select any camera-trap observation or manual field report on the left to review evidence and update response status.
              </p>
            ) : (
              <div className="space-y-4">
                {selectedSub.file_path && (
                  <WildlifeDetectionOverlay
                    src={selectedSub.file_path}
                    alt={selectedSub.filename}
                    detections={parseSubDetections(selectedSub)}
                    showOverlay={true}
                  />
                )}

                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={selectedSub.review_status || 'pending'} />
                  <DataSourceBadge dataSource={selectedSub.source_type} />
                  <span className="text-[11px] font-mono px-2 py-0.5 rounded-md bg-[#F5D8C9] text-[#795B45] font-semibold">
                    {selectedSub.model_status}
                  </span>
                  <span className="text-[11px] px-2 py-0.5 rounded-md bg-[#DCE9D5] text-[#344B36] font-semibold">
                    {getVerificationBannerLabel(selectedSub)}
                  </span>
                </div>

                <div className="bg-[#F7F5EC] rounded-2xl p-3.5 border border-[#DCE9D5] text-xs space-y-1.5">
                  <p>
                    <strong className="text-[#795B45]">Type:</strong>{' '}
                    <span className="capitalize">{selectedSub.submission_kind?.replace('_', ' ')}</span>
                  </p>
                  <p>
                    <strong className="text-[#795B45]">AI Classification:</strong>{' '}
                    {selectedSub.detected_species
                      ? `${selectedSub.detected_species} (${(Number(selectedSub.confidence || 0) * 100).toFixed(1)}%)`
                      : selectedSub.yolo_configured
                        ? 'No animals detected above threshold'
                        : 'Model unavailable (MODEL_NOT_CONFIGURED)'}
                  </p>
                  <p>
                    <strong className="text-[#795B45]">Location:</strong>{' '}
                    {selectedSub.location_name || 'Station'} ({formatCoords(selectedSub.latitude, selectedSub.longitude)})
                  </p>
                  <p>
                    <strong className="text-[#795B45]">Captured / Logged:</strong>{' '}
                    {formatDateTime(selectedSub.captured_at)}
                  </p>
                  <p className="text-[#344B36] pt-1">{selectedSub.officer_notes || selectedSub.summary}</p>
                </div>

                {renderDetectionsList(selectedSub)}

                <div className="space-y-2.5">
                  <select
                    disabled={!canVerify}
                    value={reviewSpecies}
                    onChange={(e) => setReviewSpecies(e.target.value)}
                    className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs text-[#344B36] disabled:opacity-60"
                  >
                    {SPECIES_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        Confirm category: {o.label}
                      </option>
                    ))}
                  </select>

                  <input
                    disabled={!canVerify}
                    type="text"
                    value={assignedUnit}
                    onChange={(e) => setAssignedUnit(e.target.value)}
                    placeholder="Assigned Veterinary / Beat Patrol Unit"
                    className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs disabled:opacity-60"
                  />

                  <textarea
                    disabled={!canVerify}
                    rows={2}
                    value={reviewNotes}
                    onChange={(e) => setReviewNotes(e.target.value)}
                    placeholder="Officer verification remarks..."
                    className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3 py-2 text-xs disabled:opacity-60"
                  />

                  {selectedSub.submission_kind === 'injured_animal' && (
                    <label className="flex items-center gap-2 text-xs font-semibold text-[#795B45] cursor-pointer">
                      <input
                        disabled={!canVerify}
                        type="checkbox"
                        checked={reviewImmediate}
                        onChange={(e) => setReviewImmediate(e.target.checked)}
                        className="accent-[#795B45]"
                      />
                      Trigger Critical Emergency Veterinary Alert on verify/respond
                    </label>
                  )}
                </div>

                {reviewFeedback && (
                  <p className="text-xs font-semibold bg-[#DCE9D5] text-[#344B36] px-3 py-2 rounded-xl">
                    {reviewFeedback}
                  </p>
                )}

                {canVerify ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <button
                      type="button"
                      disabled={savingReview}
                      onClick={() => handleReviewAction('verified')}
                      className="py-2.5 min-h-[42px] rounded-xl bg-[#344B36] hover:bg-[#253727] text-white text-xs font-semibold flex items-center justify-center gap-1.5 disabled:opacity-50"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 shrink-0" /> Verify
                    </button>
                    <button
                      type="button"
                      disabled={savingReview}
                      onClick={() => handleReviewAction('responding')}
                      className="py-2.5 min-h-[42px] rounded-xl bg-[#A7BE9A] hover:bg-[#93ad84] text-[#253727] text-xs font-semibold disabled:opacity-50"
                    >
                      Mark Responding
                    </button>
                    <button
                      type="button"
                      disabled={savingReview}
                      onClick={() => handleReviewAction('resolved')}
                      className="py-2.5 min-h-[42px] rounded-xl bg-white border border-[#A7BE9A] hover:bg-[#DCE9D5] text-[#344B36] text-xs font-semibold disabled:opacity-50"
                    >
                      Mark Resolved
                    </button>
                    <button
                      type="button"
                      disabled={savingReview}
                      onClick={() => handleReviewAction('rejected')}
                      className="py-2.5 min-h-[42px] rounded-xl bg-[#F5D8C9] hover:bg-[#ebc3ae] text-[#795B45] text-xs font-semibold flex items-center justify-center gap-1.5 disabled:opacity-50"
                    >
                      <XCircle className="w-3.5 h-3.5 shrink-0" /> Reject
                    </button>
                  </div>
                ) : (
                  <p className="text-xs text-[#795B45] bg-[#F5D8C9]/60 px-3 py-2 rounded-xl">
                    Officer authorization (`admin`, `senior_ranger`, or `officer`) is required to verify or update submission statuses.
                  </p>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Camera-Trap Station Telemetry Strip */}
      <div className="bg-white border border-[#DCE9D5] rounded-3xl p-4 sm:p-6 shadow-card space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <Camera className="w-5 h-5 text-[#344B36] shrink-0" />
            <h2 className="text-lg font-bold text-[#795B45]">Camera-Trap Station Telemetry</h2>
          </div>
          <span className="text-xs text-[#77796F]">{traps.length} active field stations</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {traps.map((t) => (
            <div
              key={t.id}
              className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-4 space-y-1.5"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono font-bold text-[#795B45]">{t.station_code}</span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                    t.status === 'online' ? 'bg-[#DCE9D5] text-[#344B36]' : 'bg-[#F5D8C9] text-[#795B45]'
                  }`}
                >
                  {t.status.replace('_', ' ')}
                </span>
              </div>
              <p className="text-sm font-bold text-[#344B36]">{t.name}</p>
              <div className="flex items-center justify-between text-xs text-[#795B45] pt-1">
                <span className="inline-flex items-center gap-1">
                  <Battery className="w-3.5 h-3.5" /> {t.battery_pct}%
                </span>
                <span className="inline-flex items-center gap-1">
                  <Radio className="w-3.5 h-3.5" /> {t.total_captures} captures
                </span>
              </div>
              <p className="text-[11px] text-[#77796F]">
                Last trigger: {formatDateTime(t.last_trigger_at)}
              </p>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
