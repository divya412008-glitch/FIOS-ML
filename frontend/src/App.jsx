import React from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './context/AuthContext'
import { AppLayout } from './components/layout/AppLayout'
import { LoginPage } from './pages/LoginPage'
import { DashboardPage } from './pages/DashboardPage'
import { ForestMonitoringPage } from './pages/ForestMonitoringPage'
import { FireDetectionPage } from './pages/FireDetectionPage'
import { DeforestationPage } from './pages/DeforestationPage'
import { LandslidePage } from './pages/LandslidePage'
import { WildlifePage } from './pages/WildlifePage'
import { AnimalInjuryPage } from './pages/AnimalInjuryPage'
import { PoachingAlertsPage } from './pages/PoachingAlertsPage'
import { MapPage } from './pages/MapPage'
import { AlertsPage } from './pages/AlertsPage'
import { HistoryPage } from './pages/HistoryPage'
import { ReportsPage } from './pages/ReportsPage'
import { SettingsPage } from './pages/SettingsPage'

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth()
  if (loading) {
    return (
      <div className="min-h-screen bg-[#F7F5EC] flex items-center justify-center text-[#344B36] font-semibold">
        Loading ForestVigil AI Command Center...
      </div>
    )
  }
  if (!user) {
    return <Navigate to="/login" replace />
  }
  return children
}

export default function App() {
  const { user } = useAuth()

  return (
    <Routes>
      <Route
        path="/login"
        element={user ? <Navigate to="/dashboard" replace /> : <LoginPage />}
      />

      <Route
        path="/"
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="monitoring" element={<ForestMonitoringPage />} />
        <Route path="fire-detection" element={<FireDetectionPage />} />
        <Route path="deforestation" element={<DeforestationPage />} />
        <Route path="landslide" element={<LandslidePage />} />
        <Route path="wildlife" element={<WildlifePage />} />
        <Route path="animal-injury" element={<AnimalInjuryPage />} />
        <Route path="poaching-alerts" element={<PoachingAlertsPage />} />
        <Route path="map" element={<MapPage />} />
        <Route path="alerts" element={<AlertsPage />} />
        <Route path="history" element={<HistoryPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>

      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  )
}
