'use client'

import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import {
  AuthPortal,
  AuthUser,
  fetchCurrentUser,
  loginWithCredentials,
  logoutSession,
  registerUserAccount,
} from '@/lib/api'

interface AuthContextType {
  user: AuthUser | null
  loading: boolean
  isAuthenticated: boolean
  isAdmin: boolean
  refreshUser: () => Promise<AuthUser | null>
  login: (email: string, password: string, portal: AuthPortal, rememberMe?: boolean) => Promise<AuthUser>
  register: (payload: {
    name: string
    email: string
    password: string
    confirm_password: string
    organization?: string
    accept_terms: boolean
  }) => Promise<{ registered: boolean; verification_required: boolean; email_dispatched: boolean; message: string }>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [loading, setLoading] = useState(true)

  const refreshUser = useCallback(async (): Promise<AuthUser | null> => {
    try {
      const res = await fetchCurrentUser()
      setUser(res.user)
      return res.user
    } catch {
      setUser(null)
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refreshUser()
  }, [refreshUser])

  const login = async (
    email: string,
    password: string,
    portal: AuthPortal,
    rememberMe = false
  ): Promise<AuthUser> => {
    const res = await loginWithCredentials(email, password, portal, rememberMe)
    setUser(res.user)
    return res.user
  }

  const register = async (payload: {
    name: string
    email: string
    password: string
    confirm_password: string
    organization?: string
    accept_terms: boolean
  }) => {
    return registerUserAccount(payload)
  }

  const logout = async () => {
    try {
      await logoutSession()
    } catch {
      // ignore if session already expired
    } finally {
      setUser(null)
    }
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        isAuthenticated: !!user,
        isAdmin: user?.role === 'admin',
        refreshUser,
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
