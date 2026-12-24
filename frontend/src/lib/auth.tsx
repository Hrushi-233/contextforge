import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { api, getToken, setToken } from './api'
import type { TokenResponse, User, Workspace } from './types'

interface AuthState {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, fullName: string) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState<boolean>(!!getToken())

  useEffect(() => {
    if (!getToken()) return
    api<User>('/api/auth/me')
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setLoading(false))
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const tok = await api<TokenResponse>('/api/auth/login', {
      method: 'POST',
      body: { email, password },
    })
    setToken(tok.access_token)
    const me = await api<User>('/api/auth/me')
    setUser(me)
    queryClient.clear()
  }, [queryClient])

  const register = useCallback(
    async (email: string, password: string, fullName: string) => {
      await api<User>('/api/auth/register', {
        method: 'POST',
        body: { email, password, full_name: fullName },
      })
      await login(email, password)
    },
    [login],
  )

  const logout = useCallback(async () => {
    try {
      await api('/api/auth/logout', { method: 'POST' })
    } catch {
      // token already invalid — clear locally regardless
    }
    setToken(null)
    setUser(null)
    queryClient.clear()
    window.location.href = '/login'
  }, [queryClient])

  const value = useMemo(
    () => ({ user, loading, login, register, logout }),
    [user, loading, login, register, logout],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}

// ---------------------------------------------------------------------------

const WS_KEY = 'contextforge_workspace_id'

interface WorkspaceState {
  workspaces: Workspace[]
  current: Workspace | null
  isLoading: boolean
  setCurrentId: (id: number) => void
  refresh: () => Promise<void>
}

const WorkspaceContext = createContext<WorkspaceState | null>(null)

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  // Subscribe to auth state: this provider must re-render the moment the user
  // signs in/out, otherwise `enabled` below stays stale and the workspace list
  // is never fetched (symptom: blank Workspaces page, every nav link bouncing
  // back to it). getToken() alone is NOT reactive — it reads localStorage.
  const { user } = useAuth()
  const [currentId, setCurrentIdState] = useState<number | null>(() => {
    const raw = localStorage.getItem(WS_KEY)
    return raw ? Number(raw) : null
  })

  const { data, isLoading, refetch } = useQuery({
    // user id in the key: one account's list can never leak into another's.
    queryKey: ['workspaces', user?.id ?? 0],
    queryFn: () => api<Workspace[]>('/api/workspaces'),
    staleTime: 30_000,
    enabled: !!user, // only query (and attach a token) once signed in
  })

  const workspaces = data ?? []

  // synchronous fallback so the first render after load already has a current
  // workspace (the effect below then persists it to localStorage)
  const effectiveId =
    currentId != null && workspaces.some((w) => w.id === currentId)
      ? currentId
      : workspaces.length > 0
        ? workspaces[0].id
        : null

  // keep current id valid against the loaded list
  useEffect(() => {
    if (workspaces.length === 0) return
    if (effectiveId != null && effectiveId !== currentId) {
      localStorage.setItem(WS_KEY, String(effectiveId))
      setCurrentIdState(effectiveId)
    }
  }, [workspaces, currentId, effectiveId])

  const setCurrentId = useCallback((id: number) => {
    localStorage.setItem(WS_KEY, String(id))
    setCurrentIdState(id)
  }, [])

  const refresh = useCallback(async () => {
    await refetch()
  }, [refetch])

  const current = workspaces.find((w) => w.id === effectiveId) ?? null

  const value = useMemo(
    () => ({ workspaces, current, isLoading, setCurrentId, refresh }),
    [workspaces, current, isLoading, setCurrentId, refresh],
  )
  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>
}

export function useWorkspace(): WorkspaceState {
  const ctx = useContext(WorkspaceContext)
  if (!ctx) throw new Error('useWorkspace must be used within WorkspaceProvider')
  return ctx
}

/** Convenience: current workspace id (throws if none). */
export function useWorkspaceId(): number {
  const { current } = useWorkspace()
  if (!current) throw new Error('No workspace selected')
  return current.id
}
