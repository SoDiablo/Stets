import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { authApi, type SessionUser } from '../shared/api/auth'
import { ApiError, onSessionExpired } from '../shared/api/client'
import { hadSession, rememberSession } from '../shared/api/session-hint'
import { AuthContext, type AuthState } from '../shared/hooks/useAuth'

const ME_QUERY_KEY = ['auth', 'me'] as const

/**
 * The current session's user, or null. Asks the server only if this browser had a session, so a
 * first visit causes no 401. A 401 for a browser that had one means the session ran out.
 */
async function loadSession(
  signal: AbortSignal,
  onExpired: () => void,
): Promise<SessionUser | null> {
  if (!hadSession()) return null
  try {
    const user = await authApi.me(signal)
    rememberSession(true)
    return user
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      rememberSession(false)
      onExpired()
      return null
    }
    throw error
  }
}

/** Drops every cached API result and marks the session as anonymous. */
function forgetUserData(queryClient: QueryClient) {
  queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== 'auth' })
  queryClient.setQueryData(ME_QUERY_KEY, null)
}

/**
 * Session state for the whole app (D-11): one GET /auth/me on start; login/logout update it;
 * any 401 UNAUTHENTICATED from the API clears all cached data and marks the session expired.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [sessionExpired, setSessionExpired] = useState(false)
  const [loggedOut, setLoggedOut] = useState(false)

  const me = useQuery({
    queryKey: ME_QUERY_KEY,
    queryFn: ({ signal }) => loadSession(signal, () => setSessionExpired(true)),
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
    refetchOnWindowFocus: false,
  })

  useEffect(() => {
    onSessionExpired(() => {
      if (queryClient.getQueryData(ME_QUERY_KEY)) setSessionExpired(true)
      rememberSession(false)
      forgetUserData(queryClient)
    })
    return () => onSessionExpired(null)
  }, [queryClient])

  const login = useCallback(
    async (email: string, password: string) => {
      const user = await authApi.login(email, password)
      rememberSession(true)
      forgetUserData(queryClient)
      queryClient.setQueryData<SessionUser>(ME_QUERY_KEY, {
        user_id: user.user_id,
        full_name: user.full_name,
        email: user.email,
        role: user.role,
        privacy_notice_required: user.privacy_notice_required,
      })
      setSessionExpired(false)
      setLoggedOut(false)
      return user
    },
    [queryClient],
  )

  const logout = useCallback(async () => {
    try {
      await authApi.logout()
    } finally {
      // Even if the request fails (session already gone, network), the browser forgets the user.
      rememberSession(false)
      forgetUserData(queryClient)
      setSessionExpired(false)
      setLoggedOut(true)
    }
  }, [queryClient])

  const noticeConfirmed = useCallback(() => {
    queryClient.setQueryData<SessionUser | null>(ME_QUERY_KEY, (current) =>
      current ? { ...current, privacy_notice_required: false } : current,
    )
  }, [queryClient])

  const user = me.data ?? null
  // A failed session check (server unreachable) is treated as "not logged in"; the login page
  // then reports the connection problem when the user tries to log in.
  const status: AuthState['status'] = me.isPending
    ? 'loading'
    : user
      ? 'authenticated'
      : 'anonymous'

  const value = useMemo<AuthState>(
    () => ({ status, user, sessionExpired, loggedOut, login, logout, noticeConfirmed }),
    [status, user, sessionExpired, loggedOut, login, logout, noticeConfirmed],
  )

  return <AuthContext value={value}>{children}</AuthContext>
}
