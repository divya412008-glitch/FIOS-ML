import React, { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  BarChart3,
  Bell,
  Camera,
  Flame,
  HeartPulse,
  History,
  LayoutDashboard,
  LogOut,
  Map as MapIcon,
  Menu,
  Mountain,
  Satellite,
  Search,
  Settings,
  ShieldAlert,
  Trees,
  X,
} from 'lucide-react'
import { useAuth } from '../../context/AuthContext'
import { api } from '../../services/api'
import { formatDateTime } from '../../utils/formatters'

const NAV_GROUPS = [
  {
    label: 'Command Center',
    items: [
      { to: '/dashboard', label: 'Overview', icon: LayoutDashboard },
      { to: '/monitoring', label: 'Forest Monitoring', icon: Satellite },
      { to: '/map', label: 'Interactive Map', icon: MapIcon },
    ],
  },
  {
    label: 'Satellite & Terrain AI',
    items: [
      { to: '/fire-detection', label: 'Fire Detection', icon: Flame },
      { to: '/deforestation', label: 'Deforestation', icon: Trees },
      { to: '/landslide', label: 'Landslide Detection', icon: Mountain },
    ],
  },
  {
    label: 'Wildlife & Field Ops',
    items: [
      { to: '/wildlife', label: 'Wildlife Monitoring', icon: Camera },
      { to: '/animal-injury', label: 'Animal Injury Triage', icon: HeartPulse },
      { to: '/poaching-alerts', label: 'Hunting & Poaching', icon: ShieldAlert },
    ],
  },
  {
    label: 'Response & Insights',
    items: [
      { to: '/alerts', label: 'Emergency Alerts', icon: Bell, showPendingBadge: true },
      { to: '/history', label: 'Incident History', icon: History },
      { to: '/reports', label: 'Reports', icon: BarChart3 },
      { to: '/settings', label: 'Settings', icon: Settings },
    ],
  },
]

function getGreeting() {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
}

export function AppLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [pendingAlerts, setPendingAlerts] = useState([])
  const [notifOpen, setNotifOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const notifRef = useRef(null)

  const refreshPending = () => {
    api
      .getIncidents({ status: 'pending' })
      .then((res) => setPendingAlerts(res || []))
      .catch(() => {})
  }

  useEffect(() => {
    refreshPending()
    const handler = () => refreshPending()
    window.addEventListener('forestvigil:incidents-updated', handler)
    return () => window.removeEventListener('forestvigil:incidents-updated', handler)
  }, [location.pathname])

  useEffect(() => {
    const closeOnClick = (e) => {
      if (notifRef.current && !notifRef.current.contains(e.target)) {
        setNotifOpen(false)
      }
    }
    document.addEventListener('mousedown', closeOnClick)
    return () => document.removeEventListener('mousedown', closeOnClick)
  }, [])

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  const handleSearchSubmit = (e) => {
    e.preventDefault()
    const q = searchQuery.trim()
    navigate(q ? `/history?q=${encodeURIComponent(q)}` : '/history')
  }

  const todayFormatted = new Date().toLocaleDateString('en-IN', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })

  const firstName = (user?.full_name || 'Officer').split(' ')[0]

  const sidebarContent = (
    <div className="flex flex-col h-full bg-[#344B36] text-[#F7F5EC]">
      <div className="px-5 py-5 border-b border-[#A7BE9A]/20 flex items-center justify-between">
        <div
          onClick={() => navigate('/dashboard')}
          className="flex items-center gap-3 cursor-pointer"
        >
          <div className="w-10 h-10 rounded-2xl bg-[#DCE9D5] text-[#344B36] flex items-center justify-center shadow-sm">
            <Trees className="w-6 h-6" />
          </div>
          <div>
            <p className="font-display font-bold text-lg leading-tight tracking-tight text-white">
              ForestVigil AI
            </p>
            <p className="text-[11px] text-[#DCE9D5]/80 tracking-wide">
              Environmental Intelligence
            </p>
          </div>
        </div>
        <button
          onClick={() => setSidebarOpen(false)}
          className="lg:hidden p-1.5 rounded-lg hover:bg-white/10"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <p className="px-3 mb-2 text-[10px] font-bold uppercase tracking-[0.16em] text-[#A7BE9A]">
              {group.label}
            </p>
            <div className="space-y-1">
              {group.items.map((item) => {
                const Icon = item.icon
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    onClick={() => setSidebarOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center justify-between px-3.5 py-2.5 rounded-xl text-[13px] font-medium transition-all duration-150 ${
                        isActive
                          ? 'bg-[#DCE9D5] text-[#344B36] font-bold shadow-sm'
                          : 'text-[#F7F5EC]/85 hover:bg-white/10 hover:text-white'
                      }`
                    }
                  >
                    <span className="flex items-center gap-2.5 truncate">
                      <Icon className="w-4 h-4 shrink-0" />
                      <span className="truncate">{item.label}</span>
                    </span>
                    {item.showPendingBadge && pendingAlerts.length > 0 && (
                      <span className="ml-2 px-2 py-0.5 text-[11px] font-bold rounded-full bg-[#F5D8C9] text-[#795B45]">
                        {pendingAlerts.length}
                      </span>
                    )}
                  </NavLink>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="p-4 border-t border-[#A7BE9A]/20 bg-[#273A29]/60">
        <div className="flex items-center gap-3 mb-3">
          <div className="w-9 h-9 rounded-full bg-[#DCE9D5] text-[#344B36] font-bold text-xs flex items-center justify-center shrink-0">
            {(user?.full_name || 'FO').slice(0, 2).toUpperCase()}
          </div>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-white truncate">{user?.full_name}</p>
            <p className="text-[11px] text-[#DCE9D5]/80 truncate">
              {user?.badge_id} • {user?.role?.replace('_', ' ')}
            </p>
          </div>
        </div>
        <button
          onClick={handleLogout}
          className="w-full flex items-center justify-center gap-2 py-2 rounded-xl bg-white/10 hover:bg-[#F5D8C9] hover:text-[#344B36] text-xs font-semibold transition"
        >
          <LogOut className="w-3.5 h-3.5" /> Sign Out
        </button>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen w-full flex bg-botanical-cream text-[#344B36] overflow-x-hidden">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-72 shrink-0 sticky top-0 h-screen shadow-xl">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-72 max-w-[85vw] h-full shadow-2xl">{sidebarContent}</div>
          <div
            className="flex-1 bg-[#273A29]/55 backdrop-blur-sm"
            onClick={() => setSidebarOpen(false)}
          />
        </div>
      )}

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0 max-w-full">
        <header className="sticky top-0 z-30 bg-[#F7F5EC]/88 backdrop-blur-md border-b border-[#DCE9D5] px-4 sm:px-6 lg:px-8 py-3.5">
          <div className="max-w-[1440px] w-full mx-auto flex items-center justify-between gap-2.5 sm:gap-4 min-w-0">
            <div className="flex items-center gap-2.5 sm:gap-3 min-w-0 flex-1">
              <button
                onClick={() => setSidebarOpen(true)}
                className="lg:hidden shrink-0 min-h-[40px] min-w-[40px] flex items-center justify-center p-2 rounded-xl bg-[#DCE9D5] text-[#344B36]"
                aria-label="Open menu"
              >
                <Menu className="w-5 h-5" />
              </button>
              <div className="min-w-0 flex-1">
                <p className="text-sm sm:text-base font-bold text-[#344B36] truncate">
                  {getGreeting()}, Officer {firstName}
                </p>
                <p className="text-xs text-[#77796F] truncate">
                  {todayFormatted} • {user?.division || 'Forest Surveillance Division'}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 sm:gap-3 shrink-0">
              {/* Search Bar */}
              <form onSubmit={handleSearchSubmit} className="hidden md:block relative w-64">
                <Search className="w-4 h-4 text-[#77796F] absolute left-3 top-2.5" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search incidents, sectors..."
                  className="w-full rounded-xl border border-[#DCE9D5] bg-white pl-9 pr-3 py-2 text-xs text-[#344B36] placeholder-[#77796F] focus:outline-none focus:border-[#344B36] focus:ring-2 focus:ring-[#DCE9D5] transition"
                />
              </form>

              {/* Notification Popover */}
              <div className="relative" ref={notifRef}>
                <button
                  type="button"
                  onClick={() => setNotifOpen((o) => !o)}
                  className="relative min-h-[40px] min-w-[40px] flex items-center justify-center p-2.5 rounded-xl bg-white border border-[#DCE9D5] hover:border-[#A7BE9A] text-[#344B36] transition"
                  aria-label="Pending notifications"
                >
                  <Bell className="w-4 h-4" />
                  {pendingAlerts.length > 0 && (
                    <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-[#F5D8C9] border border-[#795B45]/25 text-[#795B45] text-[10px] font-bold flex items-center justify-center">
                      {pendingAlerts.length}
                    </span>
                  )}
                </button>

                {notifOpen && (
                  <div className="fixed inset-x-4 top-[68px] sm:inset-auto sm:absolute sm:right-0 sm:top-auto sm:mt-2 sm:w-80 bg-white rounded-2xl border border-[#DCE9D5] shadow-elevated p-3 z-50 animate-fade-up">
                    <div className="flex items-center justify-between px-2 pb-2 border-b border-[#F7F5EC]">
                      <span className="text-xs font-bold text-[#795B45]">
                        Pending Alerts ({pendingAlerts.length})
                      </span>
                      <button
                        onClick={() => {
                          setNotifOpen(false)
                          navigate('/alerts')
                        }}
                        className="text-[11px] font-semibold text-[#344B36] hover:underline"
                      >
                        View all
                      </button>
                    </div>
                    <div className="max-h-64 overflow-y-auto divide-y divide-[#F7F5EC]">
                      {pendingAlerts.slice(0, 4).map((a) => (
                        <button
                          key={a.id}
                          onClick={() => {
                            setNotifOpen(false)
                            navigate('/alerts')
                          }}
                          className="w-full text-left px-2 py-2.5 hover:bg-[#F7F5EC] rounded-xl transition"
                        >
                          <p className="text-xs font-semibold text-[#344B36] truncate">
                            {a.title}
                          </p>
                          <p className="text-[11px] text-[#77796F] mt-0.5">
                            {a.incident_code} • {formatDateTime(a.detected_at)}
                          </p>
                        </button>
                      ))}
                      {pendingAlerts.length === 0 && (
                        <p className="py-6 text-center text-xs text-[#77796F]">
                          No pending emergencies right now.
                        </p>
                      )}
                    </div>
                  </div>
                )}
              </div>

              {/* Officer Profile Pill */}
              <button
                onClick={() => navigate('/settings')}
                className="inline-flex items-center gap-2.5 pl-1.5 pr-1.5 sm:pr-3 py-1.5 min-h-[40px] rounded-xl bg-white border border-[#DCE9D5] hover:border-[#A7BE9A] transition"
              >
                <span className="w-7 h-7 rounded-lg bg-[#344B36] text-[#F7F5EC] text-xs font-bold flex items-center justify-center">
                  {(user?.full_name || 'FO').slice(0, 2).toUpperCase()}
                </span>
                <span className="hidden sm:block text-left">
                  <span className="block text-xs font-bold text-[#344B36] leading-none">
                    {user?.full_name}
                  </span>
                  <span className="block text-[10px] text-[#77796F] mt-0.5">
                    {user?.badge_id}
                  </span>
                </span>
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1 min-w-0 px-4 sm:px-6 lg:px-8 py-6 max-w-[1440px] w-full mx-auto overflow-x-hidden">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
