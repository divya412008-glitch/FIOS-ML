import { useEffect, useRef, useState } from 'react'
import { API_BASE_URL } from '../services/api'

export function useLiveUpdates(onRefresh, intervalMs = 30000) {
  const [wsConnected, setWsConnected] = useState(false)
  const [lastEventAt, setLastEventAt] = useState(null)
  const cbRef = useRef(onRefresh)
  cbRef.current = onRefresh

  useEffect(() => {
    const timer = setInterval(() => {
      cbRef.current?.()
    }, intervalMs)

    let ws = null
    let closedByCleanup = false
    try {
      const wsBase = API_BASE_URL
        ? API_BASE_URL.replace(/^http/i, 'ws')
        : `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}`
      ws = new WebSocket(`${wsBase}/ws/live`)
      ws.onopen = () => setWsConnected(true)
      ws.onclose = () => {
        if (!closedByCleanup) setWsConnected(false)
      }
      ws.onerror = () => setWsConnected(false)
      ws.onmessage = () => {
        setLastEventAt(new Date().toISOString())
        cbRef.current?.()
        window.dispatchEvent(new Event('forestvigil:incidents-updated'))
      }
    } catch {
      setWsConnected(false)
    }

    return () => {
      closedByCleanup = true
      clearInterval(timer)
      if (ws && ws.readyState <= 1) {
        ws.close()
      }
    }
  }, [intervalMs])

  return { wsConnected, lastEventAt }
}
