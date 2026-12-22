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

const BACKEND_INTERNAL_URL = (process.env.BACKEND_INTERNAL_URL || 'http://127.0.0.1:8000').replace(
  /\/$/,
  ''
)

async function verifyBackendSession(sessionCookie: string): Promise<{ valid: boolean; role?: string }> {
  try {
    const res = await fetch(`${BACKEND_INTERNAL_URL}/auth/me`, {
      method: 'GET',
      headers: {
        cookie: `agentic_session=${sessionCookie}`,
      },
      cache: 'no-store',
    })
    if (!res.ok) return { valid: false }
    const data = await res.json()
    return { valid: true, role: data?.user?.role }
  } catch {
    return { valid: false }
  }
}

export async function middleware(req: NextRequest) {
  const { pathname, search } = req.nextUrl

  // Skip public, API proxy, static assets, and auth routes
  if (
    pathname.startsWith('/api') ||
    pathname.startsWith('/_next') ||
    pathname.startsWith('/favicon') ||
    pathname.startsWith('/icon') ||
    pathname === '/' ||
    pathname === '/docs' ||
    pathname === '/about' ||
    pathname === '/privacy' ||
    pathname === '/terms' ||
    pathname === '/security' ||
    pathname === '/login' ||
    pathname === '/register' ||
    pathname === '/forgot-password' ||
    pathname === '/reset-password' ||
    pathname === '/verify-email' ||
    pathname === '/admin/login'
  ) {
    return NextResponse.next()
  }

  const isAdminRoute = pathname.startsWith('/admin')
  const isProtectedUserRoute = PROTECTED_USER_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
  )

  if (!isAdminRoute && !isProtectedUserRoute) {
    return NextResponse.next()
  }

  const sessionCookie = req.cookies.get('agentic_session')?.value
  if (!sessionCookie) {
    const loginUrl = new URL(isAdminRoute ? '/admin/login' : '/login', req.url)
    loginUrl.searchParams.set('next', `${pathname}${search}`)
    return NextResponse.redirect(loginUrl)
  }

  // Strictly validate session cookie against FastAPI (rejects forged/expired/revoked tokens)
  const verified = await verifyBackendSession(sessionCookie)
  if (!verified.valid) {
    const loginUrl = new URL(isAdminRoute ? '/admin/login' : '/login', req.url)
    loginUrl.searchParams.set('next', `${pathname}${search}`)
    const resp = NextResponse.redirect(loginUrl)
    resp.cookies.delete('agentic_session')
    return resp
  }

  if (isAdminRoute && verified.role !== 'admin') {
    return NextResponse.redirect(new URL('/dashboard', req.url))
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
