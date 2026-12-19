'use client'

import React, { useEffect } from 'react'
import { usePathname, useRouter } from 'next/navigation'
import Link from 'next/link'
import { Lock, RefreshCw } from 'lucide-react'
import { useAuth } from '@/lib/auth-context'
import { PageContainer } from '@/components/ui/Primitives'

export function AuthGuard({
  children,
  requiredRole = 'user',
}: {
  children: React.ReactNode
  requiredRole?: 'user' | 'admin'
}) {
  const router = useRouter()
  const pathname = usePathname()
  const { user, loading, isAuthenticated, isAdmin } = useAuth()

  useEffect(() => {
    if (loading) return
    if (!isAuthenticated) {
      const targetLogin = requiredRole === 'admin' ? '/admin/login' : '/login'
      const next = encodeURIComponent(pathname || (requiredRole === 'admin' ? '/admin/dashboard' : '/dashboard'))
      router.replace(`${targetLogin}?next=${next}`)
    }
  }, [loading, isAuthenticated, requiredRole, pathname, router])

  if (loading || !isAuthenticated) {
    return (
      <PageContainer className="flex items-center justify-center py-20">
        <div className="flex items-center gap-2.5 text-xs font-semibold text-slate-600 bg-white border border-slate-200 rounded-xl px-5 py-3 shadow-2xs">
          <RefreshCw className="w-4 h-4 text-violet-700 animate-spin" />
          <span>Verifying authenticated session...</span>
        </div>
      </PageContainer>
    )
  }

  if (requiredRole === 'admin' && !isAdmin) {
    return (
      <PageContainer className="flex items-center justify-center py-16">
        <div className="max-w-md w-full rounded-2xl bg-white border border-rose-200 p-7 text-center space-y-4 shadow-xs">
          <div className="w-12 h-12 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 flex items-center justify-center mx-auto">
            <Lock className="w-6 h-6" />
          </div>
          <h1 className="text-lg font-bold text-slate-900">403 — Administrator Access Required</h1>
          <p className="text-xs text-slate-600 leading-relaxed">
            Your signed-in account ({user?.email}) has standard USER permissions only.
          </p>
          <div className="flex justify-center gap-2 pt-2">
            <Link
              href="/admin/login"
              className="px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
            >
              Admin Sign In
            </Link>
            <Link
              href="/dashboard"
              className="px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold"
            >
              User Dashboard
            </Link>
          </div>
        </div>
      </PageContainer>
    )
  }

  return <>{children}</>
}

