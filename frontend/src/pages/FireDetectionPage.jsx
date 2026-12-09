import React from 'react'
import { AnalysisWorkspace } from '../components/ui/AnalysisWorkspace'
import { api } from '../services/api'

export function FireDetectionPage() {
  return (
    <AnalysisWorkspace
      title="Forest Fire & Thermal Smoke Detection"
      subtitle="Upload satellite, drone, or watchtower imagery to run spectral flame & smoke pre-screening."
      bannerTitle="Phase 1 Spectral Fire Screening (CNN/YOLOv8 planned in Phase 3)"
      bannerMessage="This module executes real OpenCV HSV flame-hue + low-saturation smoke haze pixel segmentation on your upload. It does not simulate a trained CNN/YOLO prediction; trained PyTorch weights will integrate in Phase 3."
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
