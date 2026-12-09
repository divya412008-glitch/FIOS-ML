import React, { useEffect, useState } from 'react'

function useAnimatedNumber(target, duration = 450) {
  const numeric = typeof target === 'number' && !Number.isNaN(target) ? target : null
  const [display, setDisplay] = useState(numeric ?? 0)

  useEffect(() => {
    if (numeric === null) return
    let rafId
    const start = performance.now()
    const from = 0

    const step = (now) => {
      const progress = Math.min(1, (now - start) / duration)
      const eased = 1 - Math.pow(1 - progress, 3)
      setDisplay(Math.round(from + (numeric - from) * eased))
      if (progress < 1) {
        rafId = requestAnimationFrame(step)
      }
    }
    rafId = requestAnimationFrame(step)
    return () => cancelAnimationFrame(rafId)
  }, [numeric, duration])

  return numeric === null ? target : display
}

export function StatCard({
  title,
  value,
  subtitle,
  icon: Icon,
  accent = 'pastel',
  trendLabel,
  onClick,
}) {
  const animated = useAnimatedNumber(value)

  const accents = {
    pastel: 'bg-[#DCE9D5] text-[#344B36] border-[#A7BE9A]/40',
    peach: 'bg-[#F5D8C9] text-[#795B45] border-[#795B45]/15',
    sage: 'bg-[#A7BE9A]/35 text-[#344B36] border-[#A7BE9A]/50',
    forest: 'bg-[#344B36] text-[#F7F5EC] border-[#344B36]',
  }

  const topStripe = {
    pastel: 'from-[#DCE9D5] to-[#A7BE9A]/50',
    peach: 'from-[#F5D8C9] to-[#795B45]/25',
    sage: 'from-[#A7BE9A]/70 to-[#DCE9D5]',
    forest: 'from-[#344B36] to-[#795B45]/60',
  }

  return (
    <div
      onClick={onClick}
      className={`group relative overflow-hidden min-w-0 w-full h-full flex flex-col justify-between bg-white border border-[#DCE9D5] rounded-[22px] p-5 shadow-card hover:shadow-soft hover:-translate-y-0.5 transition-all duration-200 ${
        onClick ? 'cursor-pointer' : ''
      }`}
    >
      <div
        className={`absolute inset-x-0 top-0 h-1 bg-gradient-to-r ${
          topStripe[accent] || topStripe.pastel
        }`}
      />
      <div className="flex items-start justify-between gap-3 pt-0.5 min-w-0">
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-bold uppercase tracking-wider text-[#77796F] leading-snug break-words">
            {title}
          </p>
          <p className="mt-2 font-display text-2xl sm:text-3xl font-bold text-[#344B36] tracking-tight">
            {animated}
          </p>
        </div>
        {Icon && (
          <div
            className={`shrink-0 p-2.5 rounded-2xl border transition-transform duration-200 group-hover:scale-105 ${
              accents[accent] || accents.pastel
            }`}
          >
            <Icon className="w-5 h-5" />
          </div>
        )}
      </div>
      {(subtitle || trendLabel) && (
        <div className="mt-3.5 pt-3 border-t border-[#F7F5EC] flex items-center justify-between gap-2 text-xs text-[#77796F] min-w-0">
          <span className="leading-snug break-words min-w-0">{subtitle}</span>
          {trendLabel && (
            <span className="font-semibold text-[#795B45] shrink-0">{trendLabel}</span>
          )}
        </div>
      )}
    </div>
  )
}
