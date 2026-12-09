import React, { useEffect, useState } from 'react'
import { CheckCircle2, Cpu, Database, KeyRound, Save, UserCheck } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { api } from '../services/api'

export function SettingsPage() {
  const { user, setUser } = useAuth()
  const [fullName, setFullName] = useState(user?.full_name || '')
  const [division, setDivision] = useState(user?.division || '')
  const [phone, setPhone] = useState(user?.phone || '')
  const [threshold, setThreshold] = useState(user?.confidence_threshold ?? 0.55)
  const [emailAlerts, setEmailAlerts] = useState(user?.email_alerts_enabled ?? true)
  const [smsAlerts, setSmsAlerts] = useState(user?.sms_alerts_enabled ?? true)

  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')

  const [profileMsg, setProfileMsg] = useState('')
  const [pwMsg, setPwMsg] = useState('')
  const [pwError, setPwError] = useState('')
  const [health, setHealth] = useState(null)

  useEffect(() => {
    api.health().then(setHealth).catch(() => {})
  }, [])

  const saveProfile = async (e) => {
    e.preventDefault()
    setProfileMsg('')
    const updated = await api.updateProfile({
      full_name: fullName,
      division,
      phone,
      confidence_threshold: Number(threshold),
      email_alerts_enabled: emailAlerts,
      sms_alerts_enabled: smsAlerts,
    })
    setUser(updated)
    setProfileMsg('Profile and alert thresholds saved.')
  }

  const updatePassword = async (e) => {
    e.preventDefault()
    setPwMsg('')
    setPwError('')
    try {
      await api.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      })
      setCurrentPassword('')
      setNewPassword('')
      setPwMsg('Password updated successfully.')
    } catch (err) {
      setPwError(err.message)
    }
  }

  return (
    <div className="w-full max-w-full min-w-0 space-y-6 animate-fade-up">
      <div>
        <h1 className="text-2xl sm:text-3xl font-bold text-[#344B36] font-display">
          Officer Profile &amp; System Settings
        </h1>
        <p className="text-sm text-[#795B45] mt-1">
          Manage forest officer credentials, alert thresholds, and verify backend database/model readiness.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 min-w-0">
        <form
          onSubmit={saveProfile}
          className="lg:col-span-7 min-w-0 bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-5 sm:p-6 shadow-card space-y-4"
        >
          <h2 className="text-lg font-bold text-[#344B36] flex items-center gap-2">
            <UserCheck className="w-5 h-5 text-[#795B45]" />
            Officer Profile &amp; Notification Preferences
          </h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Full Name
              </label>
              <input
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Badge ID (Read-only)
              </label>
              <input
                disabled
                type="text"
                value={user?.badge_id || ''}
                className="w-full rounded-xl border border-[#DCE9D5] bg-[#F7F5EC] px-3.5 py-2 text-sm text-[#795B45]"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Forest Division
              </label>
              <input
                type="text"
                value={division}
                onChange={(e) => setDivision(e.target.value)}
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#344B36] mb-1">
                Contact Phone
              </label>
              <input
                type="text"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3.5 py-2 text-sm"
              />
            </div>
          </div>

          <div className="pt-2">
            <div className="flex justify-between text-xs font-semibold text-[#344B36] mb-1">
              <span>Minimum Detection Confidence Threshold</span>
              <span>{Math.round(threshold * 100)}%</span>
            </div>
            <input
              type="range"
              min="0.2"
              max="0.95"
              step="0.05"
              value={threshold}
              onChange={(e) => setThreshold(parseFloat(e.target.value))}
              className="w-full accent-[#344B36]"
            />
          </div>

          <div className="flex flex-wrap gap-5 pt-1 text-sm">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={emailAlerts}
                onChange={(e) => setEmailAlerts(e.target.checked)}
                className="accent-[#344B36] w-4 h-4"
              />
              Email Emergency Alerts
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={smsAlerts}
                onChange={(e) => setSmsAlerts(e.target.checked)}
                className="accent-[#344B36] w-4 h-4"
              />
              SMS Field Escalation Alerts
            </label>
          </div>

          {profileMsg && (
            <p className="text-xs font-semibold text-[#344B36] bg-[#DCE9D5] px-3 py-2 rounded-xl inline-flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4" /> {profileMsg}
            </p>
          )}

          <div>
            <button
              type="submit"
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#344B36] text-[#F7F5EC] text-sm font-semibold hover:bg-[#253727] transition"
            >
              <Save className="w-4 h-4" /> Save Preferences
            </button>
          </div>
        </form>

        <div className="lg:col-span-5 space-y-6">
          <form
            onSubmit={updatePassword}
            className="bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-6 shadow-card space-y-3"
          >
            <h2 className="text-lg font-bold text-[#344B36] flex items-center gap-2">
              <KeyRound className="w-5 h-5 text-[#795B45]" />
              Security &amp; Password
            </h2>
            <input
              required
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="Current password"
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3.5 py-2 text-sm"
            />
            <input
              required
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="New password (min 6 chars)"
              className="w-full rounded-xl border border-[#A7BE9A] bg-white px-3.5 py-2 text-sm"
            />
            {pwError && (
              <p className="text-xs bg-[#F5D8C9] text-[#7E2B19] px-3 py-2 rounded-xl">
                {pwError}
              </p>
            )}
            {pwMsg && (
              <p className="text-xs bg-[#DCE9D5] text-[#344B36] px-3 py-2 rounded-xl">
                {pwMsg}
              </p>
            )}
            <button
              type="submit"
              className="w-full py-2.5 rounded-xl bg-[#795B45] text-[#F7F5EC] text-sm font-semibold hover:bg-[#614836] transition"
            >
              Update Password
            </button>
          </form>

          <div className="bg-white/90 border border-[#A7BE9A]/60 rounded-3xl p-6 shadow-card space-y-3">
            <h2 className="text-lg font-bold text-[#344B36] flex items-center gap-2">
              <Database className="w-5 h-5 text-[#344B36]" />
              System &amp; ML Model Registry
            </h2>
            <div className="text-xs space-y-2">
              <div className="flex justify-between py-1.5 border-b border-[#DCE9D5]">
                <span className="text-[#795B45]">Active Database Engine</span>
                <span className="font-bold text-[#344B36]">
                  {health?.database_backend || 'Checking...'}
                </span>
              </div>
              {health?.database_status?.message && (
                <p className="text-[11px] text-[#77796F] bg-[#F7F5EC] p-2.5 rounded-xl border border-[#DCE9D5]">
                  {health.database_status.message}
                </p>
              )}
              {health?.models &&
                Object.entries(health.models).map(([k, info]) => {
                  const isReady = Boolean(info.configured ?? info.loaded)
                  return (
                    <div
                      key={k}
                      className="flex items-center justify-between py-1.5 border-b border-[#DCE9D5]/60"
                    >
                      <span className="inline-flex items-center gap-1.5 text-[#344B36] font-medium">
                        <Cpu className="w-3.5 h-3.5 text-[#795B45]" />
                        {info.model_name || k}
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded-md font-semibold shrink-0 ${
                          isReady
                            ? 'bg-[#DCE9D5] text-[#344B36]'
                            : 'bg-[#F5D8C9] text-[#795B45]'
                        }`}
                      >
                        {isReady ? 'Weights Loaded' : 'Not Configured'}
                      </span>
                    </div>
                  )
                })}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
