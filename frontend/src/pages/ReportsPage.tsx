import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FileText, Save, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ErrorBanner, errorMessage } from '@/components/ErrorBanner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input, Label, Textarea } from '@/components/ui/input'
import { EmptyState, LoadingBlock, Spinner } from '@/components/ui/switch'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { api, postDownload } from '@/lib/api'
import { useWorkspaceId } from '@/lib/auth'
import type { DocumentSummary, Page, Report } from '@/lib/types'
import { fmtDate } from '@/lib/utils'

export function ReportsPage() {
  const workspaceId = useWorkspaceId()
  const queryClient = useQueryClient()

  const [creating, setCreating] = useState(false)
  const [title, setTitle] = useState('Research report')
  const [picked, setPicked] = useState<number[]>([])
  const [viewingId, setViewingId] = useState<number | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [draft, setDraft] = useState('')
  const [dirty, setDirty] = useState(false)

  const { data: docs } = useQuery({
    queryKey: ['documents', workspaceId, '', '', 100],
    queryFn: () =>
      api<Page<DocumentSummary>>(`/api/workspaces/${workspaceId}/documents`, {
        query: { page_size: 100 },
      }),
  })

  const { data: reports, isLoading } = useQuery({
    queryKey: ['reports', workspaceId],
    queryFn: () => api<Report[]>(`/api/workspaces/${workspaceId}/reports`),
    refetchInterval: (q) => {
      const rows = q.state.data as Report[] | undefined
      return rows?.some((r) => ['generating', 'running', 'pending', 'queued'].includes(r.status))
        ? 3000
        : false
    },
  })

  const viewing = reports?.find((r) => r.id === viewingId) ?? null

  useEffect(() => {
    if (viewing) {
      setDraft(viewing.content_md ?? '')
      setDirty(false)
    }
  }, [viewingId, viewing])

  const create = useMutation({
    mutationFn: () =>
      api<Report>(`/api/workspaces/${workspaceId}/reports`, {
        method: 'POST',
        body: { title, document_ids: picked },
      }),
    onSuccess: (r) => {
      setCreating(false)
      setPicked([])
      queryClient.invalidateQueries({ queryKey: ['reports', workspaceId] })
      setViewingId(r.id)
    },
    onError: setError,
  })

  const save = useMutation({
    mutationFn: () =>
      api<Report>(`/api/workspaces/${workspaceId}/reports/${viewingId}`, {
        method: 'PATCH',
        body: { content_md: draft },
      }),
    onSuccess: () => {
      setDirty(false)
      queryClient.invalidateQueries({ queryKey: ['reports', workspaceId] })
    },
    onError: setError,
  })

  const remove = useMutation({
    mutationFn: (id: number) =>
      api(`/api/workspaces/${workspaceId}/reports/${id}`, { method: 'DELETE' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['reports', workspaceId] }),
  })

  function exportReport(r: Report, format: string) {
    postDownload(
      `/api/workspaces/${workspaceId}/reports/${r.id}/export?format=${format}`,
      {},
      `${r.title}.${format}`,
    ).catch((e) => window.alert(errorMessage(e)))
  }

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold">Research reports</h1>
          <p className="text-sm text-muted-foreground">
            Long-form Markdown generated from indexed evidence; editable before export.
          </p>
        </div>
        <Button onClick={() => setCreating(true)}>
          <FileText className="h-4 w-4" /> New report
        </Button>
      </div>

      <ErrorBanner error={error} />

      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <LoadingBlock />
          ) : !reports || reports.length === 0 ? (
            <EmptyState title="No reports yet" hint="Create one from two or more documents." />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Title</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Docs</TableHead>
                  <TableHead>Updated</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {reports.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className="font-medium">{r.title}</TableCell>
                    <TableCell>
                      <Badge variant={r.status === 'ready' || r.status === 'completed' ? 'success' : r.status === 'failed' || r.status === 'error' ? 'destructive' : 'warning'}>
                        {r.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-sm">{r.document_ids.length}</TableCell>
                    <TableCell className="text-xs text-muted-foreground">{fmtDate(r.updated_at)}</TableCell>
                    <TableCell className="text-right">
                      <div className="flex justify-end gap-1">
                        <Button variant="ghost" size="sm" onClick={() => setViewingId(r.id)}>
                          Open
                        </Button>
                        <Button variant="ghost" size="icon" title="Markdown" onClick={() => exportReport(r, 'md')}>
                          MD
                        </Button>
                        <Button variant="ghost" size="icon" title="PDF" onClick={() => exportReport(r, 'pdf')}>
                          PDF
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          title="Delete"
                          onClick={() => {
                            if (window.confirm(`Delete report “${r.title}”?`)) remove.mutate(r.id)
                          }}
                        >
                          <Trash2 className="h-4 w-4 text-destructive" />
                        </Button>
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
            <DialogTitle>New research report</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-1.5">
              <Label>Title</Label>
              <Input value={title} onChange={(e) => setTitle(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Documents ({picked.length} selected)</Label>
              <div className="max-h-56 space-y-1 overflow-y-auto rounded-md border border-border p-2">
                {docs?.items.map((d) => (
                  <label key={d.id} className="flex cursor-pointer items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={picked.includes(d.id)}
                      onChange={() =>
                        setPicked((p) =>
                          p.includes(d.id) ? p.filter((x) => x !== d.id) : [...p, d.id],
                        )
                      }
                      className="accent-primary"
                    />
                    <span className="truncate">{d.title}</span>
                  </label>
                ))}
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => setCreating(false)}>
                Cancel
              </Button>
              <Button size="sm" disabled={create.isPending || picked.length === 0} onClick={() => create.mutate()}>
                {create.isPending ? (
                  <>
                    <Spinner /> Generating…
                  </>
                ) : (
                  'Generate report'
                )}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={viewingId != null} onOpenChange={(o) => !o && setViewingId(null)}>
        <DialogContent className="max-w-4xl">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              {viewing?.title}
              {viewing?.status === 'error' && <Badge variant="destructive">error</Badge>}
            </DialogTitle>
          </DialogHeader>
          {!viewing ? (
            <LoadingBlock />
          ) : viewing.status === 'failed' || viewing.status === 'error' ? (
            <p className="text-sm text-destructive">{viewing.error ?? 'Report failed.'}</p>
          ) : viewing.status !== 'ready' && viewing.status !== 'completed' ? (
            <LoadingBlock label="Report still generating…" />
          ) : (
            <div className="space-y-3">
              {viewing.warnings.length > 0 && (
                <div className="space-y-0.5 rounded-md bg-warning/10 p-2 text-xs text-warning">
                  {viewing.warnings.map((w, i) => (
                    <div key={i}>⚠ {w}</div>
                  ))}
                </div>
              )}
              <Textarea
                className="min-h-[420px] font-mono text-xs"
                value={draft}
                onChange={(e) => {
                  setDraft(e.target.value)
                  setDirty(true)
                }}
              />
              <div className="flex items-center justify-between">
                <span className="text-xs text-muted-foreground">
                  Markdown source — edits can be exported as MD/PDF.
                </span>
                <div className="flex gap-2">
                  <Button variant="outline" size="sm" onClick={() => exportReport(viewing, 'md')}>
                    Export MD
                  </Button>
                  <Button variant="outline" size="sm" onClick={() => exportReport(viewing, 'pdf')}>
                    Export PDF
                  </Button>
                  <Button
                    size="sm"
                    disabled={!dirty || save.isPending}
                    onClick={() => save.mutate()}
                  >
                    {save.isPending ? <Spinner /> : <Save className="h-4 w-4" />} Save
                  </Button>
                </div>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  )
}
