import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  Eye,
  EyeOff,
  HelpCircle,
  Lock,
  Mail,
  Satellite,
  ShieldCheck,
  Trees,
  UserPlus,
  X,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'

const REMEMBER_EMAIL_KEY = 'forestvigil_remember_email'

export function LoginPage() {
  const { login, register } = useAuth()
  const navigate = useNavigate()

  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('officer@forestvigil.in')
  const [password, setPassword] = useState('Forest@123')
  const [showPassword, setShowPassword] = useState(false)
  const [rememberMe, setRememberMe] = useState(true)
  const [showForgotModal, setShowForgotModal] = useState(false)

  const [fullName, setFullName] = useState('')
  const [badgeId, setBadgeId] = useState('')
  const [division, setDivision] = useState('Nilambur North Forest Division')
  const [phone, setPhone] = useState('+91 94470 11223')

  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const saved = localStorage.getItem(REMEMBER_EMAIL_KEY)
    if (saved) {
      setEmail(saved)
    }
  }, [])

  const handleSubmit = async (e) => {
    e.preventDefault()
    setSubmitting(true)
    setError('')
    try {
      if (mode === 'login') {
        if (rememberMe) {
          localStorage.setItem(REMEMBER_EMAIL_KEY, email.trim())
        } else {
          localStorage.removeItem(REMEMBER_EMAIL_KEY)
        }
        await login(email, password)
      } else {
        await register({
          email,
          password,
          full_name: fullName,
          badge_id: badgeId,
          division,
          phone,
        })
      }
      navigate('/dashboard')
    } catch (err) {
      setError(err.message || 'Authentication failed')
    } finally {
      setSubmitting(false)
    }
  }

  const fillDemoOfficer = () => {
    setMode('login')
    setEmail('officer@forestvigil.in')
    setPassword('Forest@123')
    setError('')
  }

  return (
    <div className="min-h-screen bg-botanical-cream flex items-center justify-center p-4 sm:p-8">
      <div className="max-w-6xl w-full grid grid-cols-1 lg:grid-cols-12 bg-white rounded-[2.25rem] border border-[#DCE9D5] shadow-elevated overflow-hidden animate-fade-up">
        {/* Left Photographic Forest Section */}
        <div className="lg:col-span-6 relative min-h-[300px] lg:min-h-[680px] flex flex-col justify-between p-5 sm:p-11 text-white overflow-hidden">
          <img
            src="/images/forest-hero.jpg"
            alt="Misty Western Ghats Forest Canopy"
            className="absolute inset-0 w-full h-full object-cover scale-105"
          />
          {/* Soft green layered editorial overlay */}
          <div className="absolute inset-0 bg-gradient-to-br from-[#344B36]/88 via-[#344B36]/62 to-[#273A29]/90" />
          <div className="absolute inset-0 bg-gradient-to-t from-[#273A29]/90 via-transparent to-[#DCE9D5]/15" />

          <div className="relative z-10 flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#DCE9D5]/20 backdrop-blur-md border border-[#DCE9D5]/35 text-xs font-semibold text-[#F7F5EC]">
              <Satellite className="w-3.5 h-3.5 text-[#DCE9D5]" />
              <span>NIELIT Calicut • Environmental Intelligence</span>
            </div>
            <span className="px-3 py-1 rounded-full bg-[#F5D8C9]/90 text-[#795B45] text-[11px] font-bold tracking-wide">
              Phase 1 Platform
            </span>
          </div>

          <div className="relative z-10 my-8">
            <div className="flex items-center gap-3.5 mb-5">
              <div className="w-14 h-14 rounded-2xl bg-[#DCE9D5] text-[#344B36] flex items-center justify-center shadow-lg border border-white/50">
                <Trees className="w-8 h-8" />
              </div>
              <div>
                <h1 className="font-display text-3xl sm:text-4xl font-bold tracking-tight text-white">
                  ForestVigil AI
                </h1>
                <p className="text-xs uppercase tracking-[0.2em] text-[#DCE9D5] font-semibold mt-0.5">
                  Surveillance &amp; Early Warning
                </p>
              </div>
            </div>

            <p className="font-display text-xl sm:text-2xl leading-snug text-[#F7F5EC] max-w-md">
              Protecting living canopies with satellite intelligence and rapid field verification.
            </p>
            <p className="mt-3 text-sm text-[#DCE9D5]/90 leading-relaxed max-w-md">
              Monitor Sentinel-2 &amp; Landsat passes, NASA FIRMS thermal anomalies,
              terrain scars, and wildlife camera-trap feeds in one calm command center.
            </p>
          </div>

          <div className="relative z-10 space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              {[
                { label: 'Orbital Feeds', value: 'Sentinel-2 & FIRMS' },
                { label: 'Wildlife Ops', value: 'Camera-Trap Nodes' },
                { label: 'Triage Policy', value: 'Officer Verified' },
              ].map((item) => (
                <div
                  key={item.label}
                  className="rounded-2xl bg-white/10 backdrop-blur-md border border-white/15 px-3 py-2.5"
                >
                  <p className="text-[10px] uppercase tracking-wider text-[#DCE9D5]/80 font-semibold">
                    {item.label}
                  </p>
                  <p className="text-xs font-semibold text-white mt-0.5 truncate">
                    {item.value}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right Clean Login Card */}
        <div className="lg:col-span-6 p-5 sm:p-12 flex flex-col justify-center bg-white min-w-0">
          <div className="max-w-md w-full mx-auto">
            <div className="flex gap-1.5 p-1.5 rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] mb-7">
              <button
                type="button"
                onClick={() => {
                  setMode('login')
                  setError('')
                }}
                className={`flex-1 py-2.5 rounded-xl text-sm font-semibold transition-all ${
                  mode === 'login'
                    ? 'bg-[#344B36] text-white shadow-sm'
                    : 'text-[#795B45] hover:text-[#344B36]'
                }`}
              >
                Officer Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('register')
                  setError('')
                }}
                className={`flex-1 py-2.5 rounded-xl text-sm font-semibold transition-all ${
                  mode === 'register'
                    ? 'bg-[#344B36] text-white shadow-sm'
                    : 'text-[#795B45] hover:text-[#344B36]'
                }`}
              >
                Register Officer
              </button>
            </div>

            <div className="mb-6">
              <h2 className="font-display text-2xl sm:text-3xl font-bold text-[#795B45]">
                {mode === 'login' ? 'Officer Command Access' : 'Create Officer Profile'}
              </h2>
              <p className="text-sm text-[#77796F] mt-1.5">
                {mode === 'login'
                  ? 'Sign in with your division credentials to monitor forest sectors and verify alerts.'
                  : 'Register a forest officer account to submit reports and triage field emergencies.'}
              </p>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === 'register' && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-[#344B36] mb-1.5">
                      Full Name
                    </label>
                    <input
                      required
                      type="text"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Ranger Kavya S."
                      className="w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC]/50 px-3.5 py-2.5 text-sm text-[#344B36] placeholder-[#77796F] hover:border-[#344B36] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#344B36]/25 focus:border-[#344B36] transition"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[#344B36] mb-1.5">
                      Badge ID
                    </label>
                    <input
                      required
                      type="text"
                      value={badgeId}
                      onChange={(e) => setBadgeId(e.target.value)}
                      placeholder="KL-RFO-309"
                      className="w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC]/50 px-3.5 py-2.5 text-sm text-[#344B36] placeholder-[#77796F] hover:border-[#344B36] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#344B36]/25 focus:border-[#344B36] transition"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-semibold text-[#344B36] mb-1.5">
                      Forest Division
                    </label>
                    <input
                      required
                      type="text"
                      value={division}
                      onChange={(e) => setDivision(e.target.value)}
                      className="w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC]/50 px-3.5 py-2.5 text-sm text-[#344B36] hover:border-[#344B36] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#344B36]/25 focus:border-[#344B36] transition"
                    />
                  </div>
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-[#344B36] mb-1.5">
                  Official Email Address
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-[#77796F] absolute left-3.5 top-3.5" />
                  <input
                    required
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="officer@forestvigil.in"
                    className="w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC]/50 pl-10 pr-4 py-3 text-sm text-[#344B36] placeholder-[#77796F] hover:border-[#344B36] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#344B36]/25 focus:border-[#344B36] transition"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#344B36] mb-1.5">
                  Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-[#77796F] absolute left-3.5 top-3.5" />
                  <input
                    required
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter your password"
                    className="w-full rounded-xl border border-[#A7BE9A] bg-[#F7F5EC]/50 pl-10 pr-11 py-3 text-sm text-[#344B36] placeholder-[#77796F] hover:border-[#344B36] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#344B36]/25 focus:border-[#344B36] transition"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    className="absolute right-3 top-2.5 p-1 rounded-lg text-[#77796F] hover:text-[#344B36] hover:bg-[#DCE9D5]/60 transition"
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              {mode === 'login' && (
                <div className="flex items-center justify-between text-xs pt-0.5">
                  <label className="inline-flex items-center gap-2 text-[#344B36] cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={rememberMe}
                      onChange={(e) => setRememberMe(e.target.checked)}
                      className="w-4 h-4 rounded border-[#A7BE9A] accent-[#344B36]"
                    />
                    <span>Remember me</span>
                  </label>

                  <button
                    type="button"
                    onClick={() => setShowForgotModal(true)}
                    className="font-semibold text-[#795B45] hover:text-[#344B36] transition"
                  >
                    Forgot password?
                  </button>
                </div>
              )}

              {error && (
                <div className="rounded-xl bg-[#F5D8C9] border border-[#795B45]/25 text-[#633B2A] text-xs font-medium px-3.5 py-2.5">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-3.5 rounded-xl bg-[#344B36] hover:bg-[#273A29] text-white font-semibold text-sm flex items-center justify-center gap-2 shadow-soft transition-all disabled:opacity-60"
              >
                {mode === 'login' ? (
                  <>
                    <span>{submitting ? 'Authenticating...' : 'Sign In to ForestVigil'}</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                ) : (
                  <>
                    <UserPlus className="w-4 h-4" />
                    <span>{submitting ? 'Creating Account...' : 'Register & Enter Dashboard'}</span>
                  </>
                )}
              </button>
            </form>

            {/* Clearly Labeled Demo Credentials Card */}
            <div className="mt-6 rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-4 flex items-center justify-between gap-3">
              <div className="text-xs">
                <p className="font-bold text-[#795B45] flex items-center gap-1.5">
                  <ShieldCheck className="w-4 h-4 text-[#344B36]" />
                  Demo Officer Credentials
                </p>
                <p className="text-[#77796F] mt-0.5">
                  officer@forestvigil.in • Forest@123
                </p>
              </div>
              <button
                type="button"
                onClick={fillDemoOfficer}
                className="px-3 py-1.5 rounded-xl bg-[#DCE9D5] hover:bg-[#A7BE9A]/60 text-[#344B36] text-xs font-semibold shrink-0 transition"
              >
                Autofill
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Forgot Password Helper Modal */}
      {showForgotModal && (
        <div className="fixed inset-0 z-50 bg-[#273A29]/50 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4">
          <div className="bg-white border border-[#DCE9D5] rounded-2xl sm:rounded-3xl max-w-md w-full p-5 sm:p-6 shadow-elevated space-y-4 animate-fade-up">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="w-10 h-10 shrink-0 rounded-xl bg-[#F5D8C9] text-[#795B45] flex items-center justify-center">
                  <HelpCircle className="w-5 h-5" />
                </div>
                <div className="min-w-0">
                  <h3 className="font-display text-lg font-bold text-[#795B45]">
                    Password Assistance
                  </h3>
                  <p className="text-xs text-[#77796F]">Division IT &amp; Demo Access</p>
                </div>
              </div>
              <button
                onClick={() => setShowForgotModal(false)}
                className="shrink-0 min-h-[40px] min-w-[40px] flex items-center justify-center p-1.5 rounded-xl hover:bg-[#DCE9D5] text-[#344B36]"
                aria-label="Close modal"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-sm text-[#344B36] leading-relaxed">
              In production deployment, password resets are authorized by your Forest Division
              Administrator using your official Badge ID.
            </p>
            <div className="rounded-2xl bg-[#F7F5EC] border border-[#DCE9D5] p-3.5 text-xs space-y-1">
              <p className="font-semibold text-[#795B45]">For Internship Demonstration:</p>
              <p className="text-[#344B36]">
                Email: <strong>officer@forestvigil.in</strong>
              </p>
              <p className="text-[#344B36]">
                Password: <strong>Forest@123</strong>
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                fillDemoOfficer()
                setShowForgotModal(false)
              }}
              className="w-full py-2.5 rounded-xl bg-[#344B36] text-white text-xs font-semibold hover:bg-[#273A29] transition"
            >
              Restore Demo Credentials &amp; Close
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
