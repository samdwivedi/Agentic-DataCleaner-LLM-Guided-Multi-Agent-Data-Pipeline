'use client'

import React, { createContext, useContext, useEffect, useState } from 'react'
import {
  AuthPortal,
  AuthUser,
  fetchCurrentUser,
  loginWithCredentials,
  registerUserAccount,
} from '@/lib/api'

export interface UserProfile extends AuthUser {
  portal?: AuthPortal
}

interface AuthContextType {
  user: UserProfile | null
  token: string | null
  loading: boolean
  isAuthenticated: boolean
  isAdmin: boolean
  login: (email: string, password: string, portal: AuthPortal) => Promise<UserProfile>
  register: (payload: {
    name: string
    email: string
    password: string
    organization?: string
  }) => Promise<UserProfile>
  logout: () => void
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

const STORAGE_KEY = 'agenticdata_auth_session_v2'

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [token, setToken] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const persistSession = (nextToken: string | null, nextUser: UserProfile | null) => {
    setToken(nextToken)
    setUser(nextUser)
    try {
      if (nextToken && nextUser) {
        localStorage.setItem(STORAGE_KEY, JSON.stringify({ token: nextToken, user: nextUser }))
      } else {
        localStorage.removeItem(STORAGE_KEY)
      }
    } catch {
      // ignore storage quota failures
    }
  }

  useEffect(() => {
    let active = true
    const restore = async () => {
      try {
        const raw = localStorage.getItem(STORAGE_KEY)
        if (!raw) return
        const parsed = JSON.parse(raw)
        if (!parsed?.token) {
          localStorage.removeItem(STORAGE_KEY)
          return
        }
        const verified = await fetchCurrentUser(parsed.token)
        if (active && verified?.user) {
          persistSession(parsed.token, {
            ...verified.user,
            portal: parsed.user?.portal || (verified.user.role === 'admin' ? 'admin' : 'user'),
          })
        }
      } catch {
        if (active) persistSession(null, null)
      } finally {
        if (active) setLoading(false)
      }
    }
    restore()
    return () => {
      active = false
    }
  }, [])

  const login = async (email: string, password: string, portal: AuthPortal): Promise<UserProfile> => {
    const res = await loginWithCredentials(email, password, portal)
    const profile: UserProfile = { ...res.user, portal: res.portal }
    persistSession(res.access_token, profile)
    return profile
  }

  const register = async (payload: {
    name: string
    email: string
    password: string
    organization?: string
  }): Promise<UserProfile> => {
    const res = await registerUserAccount(payload)
    const profile: UserProfile = { ...res.user, portal: 'user' }
    persistSession(res.access_token, profile)
    return profile
  }

  const logout = () => {
    persistSession(null, null)
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        isAuthenticated: !!user && !!token,
        isAdmin: user?.role === 'admin',
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
