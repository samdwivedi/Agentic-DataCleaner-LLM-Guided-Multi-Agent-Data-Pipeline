'use client'

import React, { createContext, useContext, useState, useEffect } from 'react'

export interface UserProfile {
  id: string
  name: string
  email: string
  avatar: string
  provider: 'google' | 'email'
  role?: string
  organization?: string
  lastLogin: string
}

interface AuthContextType {
  user: UserProfile | null
  loading: boolean
  isAuthenticated: boolean
  loginWithGoogle: () => Promise<UserProfile>
  loginWithEmail: (email: string, name?: string) => Promise<UserProfile>
  logout: () => void
  updateProfile: (data: Partial<UserProfile>) => void
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

const STORAGE_KEY = 'ai_agent_user_session'

const DEFAULT_GOOGLE_USER: UserProfile = {
  id: 'usr_g_9824102',
  name: 'Alex Rivera',
  email: 'alex.rivera@enterprise.ai',
  avatar: 'https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80',
  provider: 'google',
  role: 'Lead Data Scientist',
  organization: 'Apex Research Labs',
  lastLogin: new Date().toISOString(),
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [loading, setLoading] = useState(true)

  // Initialize from localStorage on mount
  useEffect(() => {
    try {
      const stored = localStorage.getItem(STORAGE_KEY)
      if (stored) {
        setUser(JSON.parse(stored))
      }
    } catch (err) {
      console.warn('Failed to restore session from localStorage', err)
    } finally {
      setLoading(false)
    }
  }, [])

  const persistUser = (newUser: UserProfile | null) => {
    setUser(newUser)
    try {
      if (newUser) {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(newUser))
      } else {
        localStorage.removeItem(STORAGE_KEY)
      }
    } catch (err) {
      console.warn('Failed to persist session to localStorage', err)
    }
  }

  const loginWithGoogle = async (): Promise<UserProfile> => {
    setLoading(true)
    // Simulate real OAuth latency and token resolution
    await new Promise((resolve) => setTimeout(resolve, 800))
    const authenticatedUser: UserProfile = {
      ...DEFAULT_GOOGLE_USER,
      lastLogin: new Date().toISOString(),
    }
    persistUser(authenticatedUser)
    setLoading(false)
    return authenticatedUser
  }

  const loginWithEmail = async (email: string, name?: string): Promise<UserProfile> => {
    setLoading(true)
    await new Promise((resolve) => setTimeout(resolve, 600))
    const userName = name || email.split('@')[0].replace(/[._]/g, ' ').replace(/\b\w/g, l => l.toUpperCase())
    const emailUser: UserProfile = {
      id: `usr_e_${Date.now()}`,
      name: userName,
      email: email,
      avatar: `https://api.dicebear.com/7.x/initials/svg?seed=${encodeURIComponent(userName)}&backgroundColor=4f46e5`,
      provider: 'email',
      role: 'Research Engineer',
      organization: 'Personal Workspace',
      lastLogin: new Date().toISOString(),
    }
    persistUser(emailUser)
    setLoading(false)
    return emailUser
  }

  const logout = () => {
    persistUser(null)
  }

  const updateProfile = (data: Partial<UserProfile>) => {
    if (!user) return
    const updated = { ...user, ...data }
    persistUser(updated)
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        isAuthenticated: !!user,
        loginWithGoogle,
        loginWithEmail,
        logout,
        updateProfile,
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
