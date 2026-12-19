import { NextRequest, NextResponse } from 'next/server'

const PROTECTED_USER_PREFIXES = [
  '/dashboard',
  '/overview',
  '/pipeline',
  '/datasets',
  '/research',
  '/settings',
  '/audit',
]

export function middleware(req: NextRequest) {
  const { pathname, search } = req.nextUrl

  // Skip public, API proxy, static assets, and auth routes
  if (
    pathname.startsWith('/api') ||
    pathname.startsWith('/_next') ||
    pathname.startsWith('/favicon') ||
    pathname === '/login' ||
    pathname === '/register' ||
    pathname === '/forgot-password' ||
    pathname === '/reset-password' ||
    pathname === '/verify-email' ||
    pathname === '/admin/login'
  ) {
    return NextResponse.next()
  }

  const hasSessionCookie = Boolean(req.cookies.get('agentic_session')?.value)

  // Dedicated Admin routes
  if (pathname.startsWith('/admin')) {
    if (!hasSessionCookie) {
      const loginUrl = new URL('/admin/login', req.url)
      loginUrl.searchParams.set('next', `${pathname}${search}`)
      return NextResponse.redirect(loginUrl)
    }
    return NextResponse.next()
  }

  // Protected User workspace routes
  const isProtectedUserRoute = PROTECTED_USER_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
  )
  if (isProtectedUserRoute && !hasSessionCookie) {
    const loginUrl = new URL('/login', req.url)
    loginUrl.searchParams.set('next', `${pathname}${search}`)
    return NextResponse.redirect(loginUrl)
  }

  return NextResponse.next()
}

export const config = {
  matcher: [
    '/dashboard/:path*',
    '/overview/:path*',
    '/pipeline/:path*',
    '/datasets/:path*',
    '/research/:path*',
    '/settings/:path*',
    '/audit/:path*',
    '/admin/:path*',
  ],
}

