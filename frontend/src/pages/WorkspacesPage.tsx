import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2, UserPlus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { ErrorBanner } from '@/components/ErrorBanner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input, Label } from '@/components/ui/input'
import { LoadingBlock } from '@/components/ui/switch'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { api } from '@/lib/api'
import { useAuth, useWorkspace } from '@/lib/auth'
import type { Member, Workspace } from '@/lib/types'
import { fmtDate } from '@/lib/utils'

export function WorkspacesPage() {
  const { user } = useAuth()
  const { workspaces, current, setCurrentId, refresh, isLoading } = useWorkspace()
  const queryClient = useQueryClient()

  const [creating, setCreating] = useState(false)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [error, setError] = useState<unknown>(null)
  const [membersFor, setMembersFor] = useState<Workspace | null>(null)

  const create = useMutation({
    mutationFn: () =>
      api<Workspace>('/api/workspaces', {
        method: 'POST',
        body: { name, description },
      }),
    onSuccess: async (w) => {
      setCreating(false)
      setName('')
      setDescription('')
      await refresh()
      setCurrentId(w.id)
      queryClient.invalidateQueries({ queryKey: ['workspaces'] })
    },
    onError: setError,
  })

  const remove = useMutation({
    mutationFn: (id: number) => api(`/api/workspaces/${id}`, { method: 'DELETE' }),
    onSuccess: async () => {
      await refresh()
      queryClient.invalidateQueries({ queryKey: ['workspaces'] })
    },
    onError: setError,
  })

  function onCreate(e: FormEvent) {
    e.preventDefault()
    setError(null)
    create.mutate()
  }

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold">Workspaces</h1>
          <p className="text-sm text-muted-foreground">
            Every document, index, chat and evaluation is isolated per workspace.
          </p>
        </div>
        <Button onClick={() => setCreating(true)}>
          <Plus className="h-4 w-4" /> New workspace
        </Button>
      </div>

      <ErrorBanner error={error ?? remove.error} />

      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <LoadingBlock />
          ) : workspaces.length === 0 ? (
            <div className="space-y-3 p-8 text-center">
              <h2 className="text-sm font-semibold">No workspaces yet</h2>
              <p className="mx-auto max-w-md text-sm text-muted-foreground">
                A workspace holds your documents, chats, surveys, reports and
                evaluations — everything is isolated per workspace. Create your
                first one to get started.
              </p>
              <Button onClick={() => setCreating(true)}>
                <Plus className="h-4 w-4" /> Create your first workspace
              </Button>
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableHead>Description</TableHead>
                  <TableHead>Your role</TableHead>
                  <TableHead>Created</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {workspaces.map((w) => (
                  <TableRow key={w.id} className={current?.id === w.id ? 'bg-primary/10' : undefined}>
                    <TableCell className="font-medium">
                      {w.name} {current?.id === w.id && <Badge variant="outline">current</Badge>}
                    </TableCell>
                    <TableCell className="max-w-[320px] truncate text-sm text-muted-foreground" title={w.description}>
                      {w.description || '—'}
                    </TableCell>
                    <TableCell>
                      <Badge variant={w.role === 'owner' ? 'default' : 'secondary'}>{w.role}</Badge>
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">{fmtDate(w.created_at)}</TableCell>
                    <TableCell className="text-right">
                      <div className="flex justify-end gap-1">
                        <Button variant="ghost" size="sm" onClick={() => setCurrentId(w.id)}>
                          Switch
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => setMembersFor(w)}>
                          Members
                        </Button>
                        {w.role === 'owner' && (
                          <Button
                            variant="ghost"
                            size="icon"
                            title="Delete workspace"
                            onClick={() => {
                              if (window.confirm(`Delete workspace “${w.name}”? This cannot be undone.`))
                                remove.mutate(w.id)
                            }}
                          >
                            <Trash2 className="h-4 w-4 text-destructive" />
                          </Button>
                        )}
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>New workspace</DialogTitle>
          </DialogHeader>
          <form onSubmit={onCreate} className="space-y-4">
            <div className="space-y-1.5">
              <Label>Name</Label>
              <Input required value={name} onChange={(e) => setName(e.target.value)} placeholder="AIOps Research" />
            </div>
            <div className="space-y-1.5">
              <Label>Description</Label>
              <Input
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="What this workspace is for"
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" type="button" onClick={() => setCreating(false)}>
                Cancel
              </Button>
              <Button size="sm" disabled={create.isPending || !name.trim()}>
                Create
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <MembersDialog
        workspace={membersFor}
        isOwner={membersFor?.role === 'owner'}
        currentUserId={user?.id ?? 0}
        onClose={() => setMembersFor(null)}
      />
    </div>
  )
}

function MembersDialog({
  workspace,
  isOwner,
  currentUserId,
  onClose,
}: {
  workspace: Workspace | null
  isOwner: boolean
  currentUserId: number
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  const [email, setEmail] = useState('')
  const [error, setError] = useState<unknown>(null)

  const { data: members, isLoading } = useQuery({
    queryKey: ['members', workspace?.id],
    queryFn: () => api<Member[]>(`/api/workspaces/${workspace!.id}/members`),
    enabled: workspace != null,
  })

  const add = useMutation({
    mutationFn: () =>
      api<Member>(`/api/workspaces/${workspace!.id}/members`, {
        method: 'POST',
        body: { email, role: 'member' },
      }),
    onSuccess: () => {
      setEmail('')
      setError(null)
      queryClient.invalidateQueries({ queryKey: ['members', workspace?.id] })
    },
    onError: setError,
  })

  const removeMember = useMutation({
    mutationFn: (userId: number) =>
      api(`/api/workspaces/${workspace!.id}/members/${userId}`, { method: 'DELETE' }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ['members', workspace?.id] }),
    onError: setError,
  })

  return (
    <Dialog open={workspace != null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Members — {workspace?.name}</DialogTitle>
        </DialogHeader>
        {isLoading && <LoadingBlock />}
        <div className="space-y-2">
          {members?.map((m) => (
            <div key={m.id} className="flex items-center justify-between rounded-md border border-border px-3 py-2">
              <div>
                <div className="text-sm">{m.full_name || m.email}</div>
                <div className="text-xs text-muted-foreground">{m.email}</div>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={m.role === 'owner' ? 'default' : 'secondary'}>{m.role}</Badge>
                {isOwner && m.user_id !== currentUserId && (
                  <Button
                    variant="ghost"
                    size="icon"
                    title="Remove member"
                    onClick={() => removeMember.mutate(m.user_id)}
                  >
                    <Trash2 className="h-4 w-4 text-destructive" />
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
        {isOwner && (
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              if (email.trim()) add.mutate()
            }}
          >
            <Input
              type="email"
              placeholder="add by registered email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <Button size="sm" disabled={add.isPending || !email.trim()}>
              <UserPlus className="h-4 w-4" /> Add
            </Button>
          </form>
        )}
        <ErrorBanner error={error ?? add.error ?? removeMember.error} />
      </DialogContent>
    </Dialog>
  )
}
