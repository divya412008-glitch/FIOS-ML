import React, { createContext, useContext, useEffect, useState } from 'react'
import { api, getStoredToken, setStoredToken } from '../services/api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const loadUser = async () => {
    const token = getStoredToken()
    if (!token) {
      setUser(null)
      setLoading(false)
      return
    }
    try {
      const me = await api.me()
      setUser(me)
    } catch {
      setStoredToken(null)
      setUser(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadUser()
    const handleUnauthorized = () => {
      setUser(null)
    }
    window.addEventListener('forestvigil:unauthorized', handleUnauthorized)
    return () => window.removeEventListener('forestvigil:unauthorized', handleUnauthorized)
  }, [])

  const login = async (email, password) => {
    const res = await api.login(email, password)
    setStoredToken(res.access_token)
    setUser(res.user)
    return res.user
  }

  const register = async (payload) => {
    const res = await api.register(payload)
    setStoredToken(res.access_token)
    setUser(res.user)
    return res.user
  }

  const logout = () => {
    if (getStoredToken()) {
      api.logout().catch(() => {})
    }
    setStoredToken(null)
    setUser(null)
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        login,
        register,
        logout,
        refreshUser: loadUser,
        setUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return ctx
}
