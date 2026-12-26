'use client'

import React, { useState, useEffect } from 'react'
import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { useAuth } from '@/lib/auth-context'
import { BrandLogo, AppIcon } from '@/components/branding'
import { DomainIconName } from '@/design-system/icon-map'
import {
  LayoutDashboard,
  LogOut,
  ChevronDown,
  Menu,
  X,
  ShieldCheck,
  User,
} from 'lucide-react'
import clsx from 'clsx'

export function Navbar() {
  const pathname = usePathname()
  const router = useRouter()
  const { user, isAuthenticated, isAdmin, logout } = useAuth()
  const [profileOpen, setProfileOpen] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  const isAuthPage = [
    '/login',
    '/register',
    '/admin/login',
    '/forgot-password',
    '/reset-password',
    '/verify-email',
  ].includes(pathname || '')

  const navLinks: Array<{ name: string; href: string; iconKey: DomainIconName }> = [
    { name: 'Dashboard', href: '/dashboard', iconKey: 'overview' },
    { name: 'Pipeline', href: '/pipeline', iconKey: 'pipeline' },
    { name: 'Research', href: '/research', iconKey: 'research' },
    { name: 'Settings', href: '/settings', iconKey: 'settings' },
    ...(isAdmin
      ? [
          { name: 'Admin', href: '/admin/dashboard', iconKey: 'administration' as DomainIconName },
          { name: 'Observability', href: '/admin/observability', iconKey: 'observability' as DomainIconName },
        ]
      : []),
  ]

  const handleSignOut = async () => {
    await logout()
    setProfileOpen(false)
    router.push('/login')
  }

  return (
    <header className="sticky top-0 z-40 w-full border-b border-slate-200/90 bg-white/90 backdrop-blur-md">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        
        <div className="flex items-center gap-6 min-w-0">
          <Link
            href="/"
            className="group flex items-center shrink-0 rounded-lg px-1 py-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-600 focus-visible:ring-offset-2"
          >
            <BrandLogo size="md" />
          </Link>

          {isAuthenticated && !isAuthPage && (
            <nav className="hidden lg:flex items-center gap-1">
              {navLinks.map((link) => {
                const isActive =
                  pathname === link.href ||
                  (link.href === '/overview' && pathname === '/datasets') ||
                  (link.href !== '/' && pathname?.startsWith(link.href))
                return (
                  <Link
                    key={link.href}
                    href={link.href}
                    className={clsx(
                      'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors whitespace-nowrap',
                      isActive
                        ? 'bg-violet-50 text-violet-800 border border-violet-200/80'
                        : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                    )}
                  >
                    <AppIcon
                      name={link.iconKey}
                      size="xs"
                      filled={isActive}
                      className={isActive ? 'text-violet-700' : 'text-slate-500'}
                    />
                    <span>{link.name}</span>
                  </Link>
                )
              })}
            </nav>
          )}
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          {isAuthenticated && user ? (
            <div className="relative">
              <button
                onClick={() => setProfileOpen(!profileOpen)}
                className="flex items-center gap-2 pl-1.5 pr-2.5 py-1 rounded-full bg-white hover:bg-slate-50 border border-slate-200 transition-colors"
              >
                <span
                  className={`w-6 h-6 rounded-full flex items-center justify-center text-[11px] font-bold text-white shrink-0 ${
                    user.role === 'admin' ? 'bg-amber-600' : 'bg-violet-700'
                  }`}
                >
                  {user.name.slice(0, 1).toUpperCase()}
                </span>
                <span className="text-xs font-semibold text-slate-800 hidden sm:inline">
                  {user.name.split(' ')[0]}
                </span>
                <span
                  className={`hidden md:inline-flex px-1.5 py-0.5 rounded text-[10px] font-bold uppercase tracking-wide ${
                    user.role === 'admin'
                      ? 'bg-amber-50 text-amber-800 border border-amber-200'
                      : 'bg-violet-50 text-violet-700 border border-violet-200'
                  }`}
                >
                  {user.role}
                </span>
                <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
              </button>

              {profileOpen && (
                <div className="absolute right-0 mt-2 w-60 rounded-xl bg-white border border-slate-200 shadow-lg p-2 z-50">
                  <div className="p-2.5 border-b border-slate-100 mb-1">
                    <p className="text-xs font-semibold text-slate-900 truncate">{user.name}</p>
                    <p className="text-[11px] text-slate-500 truncate">{user.email}</p>
                    <div
                      className={`mt-1.5 inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                        user.role === 'admin'
                          ? 'bg-amber-50 text-amber-800 border-amber-200'
                          : 'bg-violet-50 text-violet-700 border-violet-200'
                      }`}
                    >
                      <ShieldCheck className="w-3 h-3" />
                      <span>{user.role === 'admin' ? 'Administrator Session' : 'Standard User Session'}</span>
                    </div>
                  </div>

                  <Link
                    href="/settings"
                    onClick={() => setProfileOpen(false)}
                    className="flex items-center gap-2 px-2.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 rounded-lg"
                  >
                    <User className="w-3.5 h-3.5 text-slate-400" />
                    <span>{user.role === 'admin' ? 'Admin & Settings' : 'Settings & Account'}</span>
                  </Link>
                  <Link
                    href={isAdmin ? '/admin/dashboard' : '/dashboard'}
                    onClick={() => setProfileOpen(false)}
                    className="flex items-center gap-2 px-2.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 rounded-lg"
                  >
                    <LayoutDashboard className="w-3.5 h-3.5 text-slate-400" />
                    <span>{isAdmin ? 'Admin Console' : 'User Dashboard'}</span>
                  </Link>
                  <button
                    onClick={handleSignOut}
                    className="w-full flex items-center gap-2 px-2.5 py-2 text-xs font-medium text-rose-600 hover:bg-rose-50 rounded-lg text-left"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    <span>Sign Out</span>
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <Link
                href="/admin/login"
                className="hidden sm:inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold text-slate-600 hover:text-slate-900 hover:bg-slate-100"
              >
                <span>Admin</span>
              </Link>
              <Link
                href="/login"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 transition-colors"
              >
                <span>Sign In</span>
              </Link>
              <Link
                href="/register"
                className="hidden sm:inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-violet-700 hover:bg-violet-800 text-xs font-semibold text-white transition-colors shadow-2xs"
              >
                <span>Get Started</span>
              </Link>
            </div>
          )}

          <button
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100 border border-slate-200"
            aria-label="Toggle navigation"
          >
            {mobileMenuOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {mobileMenuOpen && isAuthenticated && (
        <div className="lg:hidden border-t border-slate-200 bg-white px-4 py-3 space-y-1">
          {navLinks.map((link) => {
            const isActive = pathname === link.href
            return (
              <Link
                key={link.href}
                href={link.href}
                onClick={() => setMobileMenuOpen(false)}
                className={clsx(
                  'flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-semibold',
                  isActive ? 'bg-violet-50 text-violet-800' : 'text-slate-700 hover:bg-slate-50'
                )}
              >
                <AppIcon name={link.iconKey} size="sm" filled={isActive} className={isActive ? 'text-violet-700' : 'text-slate-500'} />
                <span>{link.name}</span>
              </Link>
            )
          })}
        </div>
      )}
    </header>
  )
}
