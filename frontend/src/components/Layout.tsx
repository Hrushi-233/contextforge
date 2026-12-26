import {
  BarChart3,
  BookOpenText,
  FileText,
  FlaskConical,
  GitCompare,
  LayoutDashboard,
  LogOut,
  MessagesSquare,
  Search,
  Server,
  Settings2,
  UploadCloud,
} from 'lucide-react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { useAuth, useWorkspace } from '@/lib/auth'
import { cn } from '@/lib/utils'

const nav = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/research', label: 'Research Chat', icon: MessagesSquare },
  { to: '/documents', label: 'Documents', icon: UploadCloud },
  { to: '/retrieval', label: 'Retrieval Lab', icon: Search },
  { to: '/compare', label: 'Compare', icon: GitCompare },
  { to: '/surveys', label: 'Surveys', icon: BookOpenText },
  { to: '/reports', label: 'Reports', icon: FileText },
  { to: '/evaluation', label: 'Evaluation', icon: FlaskConical },
  { to: '/monitoring', label: 'Monitoring', icon: Server },
  { to: '/workspaces', label: 'Workspaces', icon: Settings2 },
]

export function Layout() {
  const { user, logout } = useAuth()
  const { workspaces, current, setCurrentId } = useWorkspace()
  const navigate = useNavigate()

  return (
    <div className="flex h-full">
      <aside className="flex w-56 shrink-0 flex-col border-r border-border bg-card/60">
        <div className="px-4 py-4">
          <div id="brand-title" className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-sm font-bold text-primary-foreground">
              CF
            </div>
            <div className="leading-tight">
              <div className="text-sm font-semibold">ContextForge</div>
              <div className="text-[11px] text-muted-foreground">Retrieve. Reason. Verify.</div>
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2 pb-3">
          {nav.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm transition-colors',
                  isActive
                    ? 'bg-primary/15 text-primary'
                    : 'text-muted-foreground hover:bg-accent hover:text-foreground',
                )
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-border px-3 py-3">
          <div className="mb-2 truncate text-xs text-muted-foreground" title={user?.email}>
            {user?.full_name || user?.email}
          </div>
          <Button variant="ghost" size="sm" className="w-full justify-start" onClick={() => logout()}>
            <LogOut className="h-4 w-4" /> Sign out
          </Button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-border bg-card/40 px-5">
          <div className="flex items-center gap-3">
            <span className="text-sm text-muted-foreground">Workspace</span>
            <select
              className="h-8 rounded-md border border-input bg-background px-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              value={current?.id ?? ''}
              onChange={(e) => {
                const id = Number(e.target.value)
                setCurrentId(id)
                navigate('/dashboard')
              }}
            >
              {workspaces.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
            {current && <Badge variant="outline">{current.role}</Badge>}
          </div>
          <div className="flex items-center gap-2">
            <Badge variant="secondary">
              <BarChart3 className="mr-1 h-3 w-3" /> mock LLM
            </Badge>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto px-6 py-5">
          <div className="mx-auto w-full max-w-6xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
