import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpenText, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { ErrorBanner, errorMessage } from '@/components/ErrorBanner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input, Label } from '@/components/ui/input'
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
import type { DocumentSummary, Page, Survey } from '@/lib/types'
import { cn, fmtDate } from '@/lib/utils'

export function SurveysPage() {
  const workspaceId = useWorkspaceId()
  const queryClient = useQueryClient()

  const [creating, setCreating] = useState(false)
  const [title, setTitle] = useState('Literature survey')
  const [picked, setPicked] = useState<number[]>([])
  const [viewing, setViewing] = useState<Survey | null>(null)
  const [error, setError] = useState<unknown>(null)

  const { data: docs } = useQuery({
    queryKey: ['documents', workspaceId, '', '', 100],
    queryFn: () =>
      api<Page<DocumentSummary>>(`/api/workspaces/${workspaceId}/documents`, {
        query: { page_size: 100 },
      }),
  })

  const { data: surveys, isLoading } = useQuery({
    queryKey: ['surveys', workspaceId],
    queryFn: () => api<Survey[]>(`/api/workspaces/${workspaceId}/surveys`),
    refetchInterval: (q) => {
      const rows = q.state.data as Survey[] | undefined
      return rows?.some((s) => ['generating', 'running', 'pending', 'queued'].includes(s.status))
        ? 3000
        : false
    },
  })

  const create = useMutation({
    mutationFn: () =>
      api<Survey>(`/api/workspaces/${workspaceId}/surveys`, {
        method: 'POST',
        body: { title, document_ids: picked },
      }),
    onSuccess: (s) => {
      setCreating(false)
      setPicked([])
      queryClient.invalidateQueries({ queryKey: ['surveys', workspaceId] })
      setViewing(s)
    },
    onError: setError,
  })

  const remove = useMutation({
    mutationFn: (id: number) =>
      api(`/api/workspaces/${workspaceId}/surveys/${id}`, { method: 'DELETE' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['surveys', workspaceId] }),
  })

  function exportSurvey(s: Survey, format: string) {
    postDownload(
      `/api/workspaces/${workspaceId}/surveys/${s.id}/export?format=${format}`,
      {},
      `${s.title}.${format}`,
    ).catch((e) => window.alert(errorMessage(e)))
  }

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold">Literature surveys</h1>
          <p className="text-sm text-muted-foreground">
            Tabular synthesis across selected documents — every row links back to sources.
          </p>
        </div>
        <Button onClick={() => setCreating(true)}>
          <BookOpenText className="h-4 w-4" /> New survey
        </Button>
      </div>

      <ErrorBanner error={error} />

      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <LoadingBlock />
          ) : !surveys || surveys.length === 0 ? (
            <EmptyState
              title="No surveys yet"
              hint="Create one from two or more indexed documents."
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Title</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Rows</TableHead>
                  <TableHead>Created</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {surveys.map((s) => (
                  <TableRow key={s.id}>
                    <TableCell className="font-medium">{s.title}</TableCell>
                    <TableCell>
                      <Badge variant={s.status === 'ready' || s.status === 'completed' ? 'success' : s.status === 'failed' || s.status === 'error' ? 'destructive' : 'warning'}>
                        {s.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-sm">{s.rows.length}</TableCell>
                    <TableCell className="text-xs text-muted-foreground">{fmtDate(s.created_at)}</TableCell>
                    <TableCell className="text-right">
                      <div className="flex justify-end gap-1">
                        <Button variant="ghost" size="sm" onClick={() => setViewing(s)}>
                          View
                        </Button>
                        <Button variant="ghost" size="icon" title="CSV" onClick={() => exportSurvey(s, 'csv')}>
                          CSV
                        </Button>
                        <Button variant="ghost" size="icon" title="Markdown" onClick={() => exportSurvey(s, 'md')}>
                          MD
                        </Button>
                        <Button variant="ghost" size="icon" title="PDF" onClick={() => exportSurvey(s, 'pdf')}>
                          PDF
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          title="Delete"
                          onClick={() => {
                            if (window.confirm(`Delete survey “${s.title}”?`)) remove.mutate(s.id)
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

      {/* create dialog */}
      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>New literature survey</DialogTitle>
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
                  'Generate survey'
                )}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      {/* view dialog */}
      <Dialog open={viewing != null} onOpenChange={(o) => !o && setViewing(null)}>
        <DialogContent className="max-w-4xl">
          <DialogHeader>
            <DialogTitle>{viewing?.title}</DialogTitle>
          </DialogHeader>
          {viewing && <SurveyTable survey={viewing} />}
        </DialogContent>
      </Dialog>
    </div>
  )
}

function SurveyTable({ survey }: { survey: Survey }) {
  if (survey.status === 'failed' || survey.status === 'error') {
    return <p className="text-sm text-destructive">{survey.error ?? 'Survey failed.'}</p>
  }
  if (survey.status !== 'ready' && survey.status !== 'completed') {
    return <LoadingBlock label="Survey still generating…" />
  }
  const fields = Object.keys(survey.field_titles)
  if (survey.rows.length === 0) return <p className="text-sm text-muted-foreground">No rows produced.</p>
  return (
    <div className="space-y-3">
      {survey.warnings.length > 0 && (
        <div className="space-y-0.5 rounded-md bg-warning/10 p-2 text-xs text-warning">
          {survey.warnings.map((w, i) => (
            <div key={i}>⚠ {w}</div>
          ))}
        </div>
      )}
      <Table>
        <TableHeader>
          <TableRow>
            {fields.map((f) => (
              <TableHead key={f}>{survey.field_titles[f]}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {survey.rows.map((r, i) => (
            <TableRow key={i}>
              {fields.map((f) => (
                <TableCell key={f} className={cn('align-top text-xs')}>
                  {formatCell(r[f])}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

function formatCell(v: unknown): string {
  if (v == null) return '—'
  if (Array.isArray(v)) return v.map((x) => String(x)).join(', ')
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}
