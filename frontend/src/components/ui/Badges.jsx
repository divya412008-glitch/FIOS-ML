import React from 'react'
import { AlertTriangle, Cpu, Database, FlaskConical } from 'lucide-react'
import { CATEGORY_META, SEVERITY_META, STATUS_META } from '../../utils/formatters'

export function CategoryBadge({ category }) {
  const meta = CATEGORY_META[category] || {
    label: category,
    bg: '#DCE9D5',
    text: '#344B36',
  }
  return (
    <span
      className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold tracking-tight"
      style={{ backgroundColor: meta.bg, color: meta.text }}
    >
      {meta.label}
    </span>
  )
}

export function StatusBadge({ status }) {
  const meta = STATUS_META[status] || STATUS_META.pending
  return (
    <span
      className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold"
      style={{ backgroundColor: meta.bg, color: meta.text }}
    >
      <span
        className="w-1.5 h-1.5 rounded-full"
        style={{ backgroundColor: meta.dot }}
      />
      {meta.label}
    </span>
  )
}

export function SeverityBadge({ severity }) {
  const meta = SEVERITY_META[severity] || SEVERITY_META.medium
  return (
    <span
      className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold uppercase tracking-wider"
      style={{ backgroundColor: meta.bg, color: meta.text }}
    >
      {meta.label}
    </span>
  )
}

export function DataSourceBadge({ isDemo, dataSource }) {
  if (isDemo || dataSource === 'demo_sample') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-semibold bg-[#F5D8C9] text-[#795B45] border border-[#795B45]/20">
        <FlaskConical className="w-3 h-3" />
        Demo Sample
      </span>
    )
  }
  const sourceLabels = {
    uploaded_analysis: 'Uploaded CV Analysis',
    nasa_firms: 'NASA FIRMS',
    camera_trap_upload: 'Camera-Trap Upload',
    camera_trap_inbox: 'Camera-Trap Inbox',
    manual_field_report: 'Manual Field Report',
    sentinel2_dem_screening: 'Sentinel-2 + DEM',
    sentinel2_ndvi_screening: 'Sentinel-2 NDVI',
  }
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-semibold bg-[#DCE9D5] text-[#344B36] border border-[#A7BE9A]">
      <Database className="w-3 h-3" />
      {sourceLabels[dataSource] || 'Field Submission'}
    </span>
  )
}

export function ModelNoticeBanner({ title, message, tone = 'info' }) {
  const isWarn = tone === 'warning'
  return (
    <div
      className={`rounded-2xl border px-4 py-3 flex items-start gap-3 text-sm ${
        isWarn
          ? 'bg-[#F5D8C9]/65 border-[#795B45]/25 text-[#5D412E]'
          : 'bg-[#DCE9D5]/70 border-[#A7BE9A] text-[#344B36]'
      }`}
    >
      {isWarn ? (
        <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5 text-[#795B45]" />
      ) : (
        <Cpu className="w-5 h-5 shrink-0 mt-0.5 text-[#344B36]" />
      )}
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold text-[#344B36] break-words">{title}</p>}
        <p className="text-xs sm:text-sm leading-relaxed opacity-90 break-words">{message}</p>
      </div>
    </div>
  )
}
