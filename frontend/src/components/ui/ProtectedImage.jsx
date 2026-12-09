import React, { useEffect, useState } from 'react'
import { ImageOff, Loader2 } from 'lucide-react'
import { getStoredToken, resolveApiUrl } from '../../services/api'

/**
 * Renders either a standard URL (/uploads/...) or a JWT-protected backend media URL (/api/...).
 * Protected wildlife uploads require Bearer authentication and are fetched as Blob URLs.
 */
export function ProtectedImage({ src, alt = 'Evidence image', className = '', onImageLoad }) {
  const [resolvedSrc, setResolvedSrc] = useState('')
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (!src) {
      setResolvedSrc('')
      setFailed(false)
      return undefined
    }

    if (!src.startsWith('/api/')) {
      setResolvedSrc(src.startsWith('/uploads/') ? resolveApiUrl(src) : src)
      setFailed(false)
      return undefined
    }

    let cancelled = false
    let objectUrl = ''
    setLoading(true)
    setFailed(false)

    const token = getStoredToken()
    fetch(resolveApiUrl(src), {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then((res) => {
        if (!res.ok) throw new Error('Protected image fetch failed')
        return res.blob()
      })
      .then((blob) => {
        if (cancelled) return
        objectUrl = URL.createObjectURL(blob)
        setResolvedSrc(objectUrl)
      })
      .catch(() => {
        if (!cancelled) setFailed(true)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl)
      }
    }
  }, [src])

  if (!src) return null

  if (loading) {
    return (
      <div className={`flex items-center justify-center bg-[#DCE9D5]/40 text-[#344B36] ${className}`}>
        <Loader2 className="w-5 h-5 animate-spin" />
      </div>
    )
  }

  if (failed || !resolvedSrc) {
    return (
      <div className={`flex flex-col items-center justify-center gap-1 bg-[#F5D8C9]/45 text-[#795B45] text-xs p-3 ${className}`}>
        <ImageOff className="w-5 h-5" />
        <span>Protected image unavailable</span>
      </div>
    )
  }

  return (
    <img
      src={resolvedSrc}
      alt={alt}
      className={className}
      onLoad={(e) => {
        if (onImageLoad) {
          onImageLoad({
            naturalWidth: e.currentTarget.naturalWidth,
            naturalHeight: e.currentTarget.naturalHeight,
          })
        }
      }}
    />
  )
}
