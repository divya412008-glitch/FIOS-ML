import React, { useEffect, useRef } from 'react'
import L from 'leaflet'
import { CATEGORY_META, formatCoords } from '../../utils/formatters'

export function ForestMap({
  incidents = [],
  sectors = [],
  cameraTraps = [],
  hotspots = [],
  showSectors = true,
  showCameraTraps = true,
  showHotspots = true,
  basemap = 'osm',
  heightClass = 'h-[480px]',
  onSelectIncident,
}) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const layerGroupRef = useRef(null)
  const tileLayerRef = useRef(null)

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return

    const map = L.map(containerRef.current, {
      center: [11.18, 76.42],
      zoom: 9,
      zoomControl: true,
    })

    const osm = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 18,
    })
    osm.addTo(map)
    tileLayerRef.current = osm

    const group = L.layerGroup().addTo(map)
    mapRef.current = map
    layerGroupRef.current = group

    return () => {
      map.remove()
      mapRef.current = null
      layerGroupRef.current = null
    }
  }, [])

  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    if (tileLayerRef.current) {
      map.removeLayer(tileLayerRef.current)
    }
    const nextUrl =
      basemap === 'satellite'
        ? 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'
        : 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png'
    const nextAttr =
      basemap === 'satellite'
        ? 'Tiles &copy; Esri World Imagery'
        : '&copy; OpenStreetMap contributors'

    const layer = L.tileLayer(nextUrl, { attribution: nextAttr, maxZoom: 18 })
    layer.addTo(map)
    tileLayerRef.current = layer
  }, [basemap])

  useEffect(() => {
    const group = layerGroupRef.current
    if (!group) return
    group.clearLayers()

    if (showSectors) {
      sectors.forEach((sec) => {
        const circle = L.circle([sec.latitude, sec.longitude], {
          radius: 7500,
          color: '#344B36',
          weight: 1.5,
          fillColor: '#A7BE9A',
          fillOpacity: 0.16,
          dashArray: '4 4',
        })
        circle.bindPopup(`
          <div style="min-width:190px">
            <div style="font-size:11px;font-weight:700;color:#795B45">${sec.code}</div>
            <div style="font-weight:700;font-size:14px;color:#344B36">${sec.name}</div>
            <div style="font-size:12px;margin-top:4px">Canopy: <b>${sec.canopy_cover_pct}%</b> | NDVI: <b>${sec.ndvi_mean}</b></div>
            <div style="font-size:11px;color:#795B45;margin-top:2px">Imagery: ${sec.imagery_status} (${sec.cloud_cover_pct}% cloud)</div>
          </div>
        `)
        circle.addTo(group)
      })
    }

    if (showCameraTraps) {
      cameraTraps.forEach((trap) => {
        const marker = L.circleMarker([trap.latitude, trap.longitude], {
          radius: 6,
          color: '#F7F5EC',
          weight: 2,
          fillColor: '#795B45',
          fillOpacity: 0.95,
        })
        marker.bindPopup(`
          <div>
            <div style="font-size:11px;font-weight:700;color:#795B45">CAMERA TRAP • ${trap.station_code}</div>
            <div style="font-weight:700;color:#344B36">${trap.name}</div>
            <div style="font-size:12px;margin-top:4px">Status: <b>${trap.status}</b> | Battery: <b>${trap.battery_pct}%</b></div>
          </div>
        `)
        marker.addTo(group)
      })
    }

    if (showHotspots) {
      hotspots.forEach((hs) => {
        const ring = L.circleMarker([hs.latitude, hs.longitude], {
          radius: 13,
          color: '#795B45',
          weight: 2,
          fillColor: '#F5D8C9',
          fillOpacity: 0.55,
        })
        ring.bindPopup(`
          <div>
            <div style="font-size:11px;font-weight:700;color:#B84A2E">${hs.is_demo ? 'DEMO FIRMS HOTSPOT' : 'NASA FIRMS HOTSPOT'}</div>
            <div style="font-weight:700;color:#344B36">${hs.satellite}</div>
            <div style="font-size:12px;margin-top:4px">Brightness: <b>${hs.brightness_k}K</b> | FRP: <b>${hs.frp_mw} MW</b></div>
            <div style="font-size:11px;color:#795B45">${formatCoords(hs.latitude, hs.longitude)}</div>
          </div>
        `)
        ring.addTo(group)
      })
    }

    incidents.forEach((inc) => {
      const meta = CATEGORY_META[inc.category] || {
        label: inc.category,
        markerColor: '#344B36',
      }
      const marker = L.circleMarker([inc.latitude, inc.longitude], {
        radius: inc.severity === 'critical' ? 10 : 8,
        color: '#F7F5EC',
        weight: 2.5,
        fillColor: meta.markerColor,
        fillOpacity: 0.95,
      })

      const popupEl = document.createElement('div')
      popupEl.style.minWidth = '210px'
      popupEl.innerHTML = `
        <div style="font-size:10px;font-weight:700;text-transform:uppercase;color:#795B45">
          ${inc.incident_code} • ${inc.is_demo ? 'DEMO' : 'RECORDED'}
        </div>
        <div style="font-weight:700;font-size:13px;color:#344B36;margin-top:2px">${inc.title}</div>
        <div style="font-size:11px;margin-top:4px">
          Category: <b>${meta.label}</b><br/>
          Status: <b>${inc.status}</b> • Conf: <b>${inc.confidence != null ? `${Math.round(inc.confidence * 100)}%` : 'Unavailable'}</b><br/>
          ${formatCoords(inc.latitude, inc.longitude)}
        </div>
      `
      if (onSelectIncident) {
        const btn = document.createElement('button')
        btn.textContent = 'Inspect & Verify'
        btn.style.cssText =
          'margin-top:8px;width:100%;padding:6px 10px;background:#344B36;color:#F7F5EC;border:none;border-radius:8px;font-size:11px;font-weight:600;cursor:pointer;'
        btn.onclick = () => onSelectIncident(inc)
        popupEl.appendChild(btn)
      }

      marker.bindPopup(popupEl)
      marker.addTo(group)
    })
  }, [incidents, sectors, cameraTraps, hotspots, showSectors, showCameraTraps, showHotspots, onSelectIncident])

  return (
    <div
      ref={containerRef}
      className={`w-full ${heightClass} rounded-2xl border border-[#A7BE9A] overflow-hidden shadow-card`}
    />
  )
}
