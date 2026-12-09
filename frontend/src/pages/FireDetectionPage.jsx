import React from 'react'
import { AnalysisWorkspace } from '../components/ui/AnalysisWorkspace'
import { api } from '../services/api'

export function FireDetectionPage() {
  return (
    <AnalysisWorkspace
      title="Forest Fire & Thermal Smoke Detection"
      subtitle="Upload satellite, drone, or watchtower imagery to run spectral flame & smoke pre-screening."
      bannerTitle="YOLOv8n Forest Fire & Smoke Prototype (D-Fire Trained)"
      bannerMessage="This module executes the isolated YOLOv8n fire & smoke detector (falling back to OpenCV HSV pre-screening if weights are unavailable). All AI detections require Forest Officer verification."
      primaryLabel="Upload Forest / Satellite Fire Image"
      endpointFn={api.analyzeFire}
      defaultCoords={{
        lat: 11.2842,
        lng: 76.2315,
        location: 'Karulai Ridge Beat, Nilambur North',
      }}
      onIncidentCreated={() =>
        window.dispatchEvent(new Event('forestvigil:incidents-updated'))
      }
    />
  )
}
