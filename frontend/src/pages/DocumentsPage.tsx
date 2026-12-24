import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Eye, RefreshCw, Search, Trash2, Upload } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { ErrorBanner, errorMessage } from '@/components/ErrorBanner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { EmptyState, LoadingBlock } from '@/components/ui/switch'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { api, downloadFile } from '@/lib/api'
import { useWorkspaceId } from '@/lib/auth'
import type { DocumentSummary, Page, UploadResult } from '@/lib/types'
import { fmtBytes, fmtDate } from '@/lib/utils'

interface SectionOut {
  id: number
  heading: string | null
  level: number | null
  page_start: number | null
  text_excerpt?: string | null
  [k: string]: unknown
}

const statusVariant = (s: string) =>
  s === 'processed' ? 'success' : s === 'error' ? 'destructive' : 'warning'

export function DocumentsPage() {
  const workspaceId = useWorkspaceId()
  const queryClient = useQueryClient()
  const fileRef = useRef<HTMLInputElement>(null)

  const [q, setQ] = useState('')
  const [status, setStatus] = useState('')
  const [uploading, setUploading] = useState(false)
  const [uploadMsgs, setUploadMsgs] = useState<string[]>([])
  const [uploadErr, setUploadErr] = useState<unknown>(null)
  const [sectionsDoc, setSectionsDoc] = useState<DocumentSummary | null>(null)

  const { data, isLoading, error } = useQuery({
    queryKey: ['documents', workspaceId, q, status],
    queryFn: () =>
      api<Page<DocumentSummary>>(`/api/workspaces/${workspaceId}/documents`, {
        query: { q: q || undefined, status_filter: status || undefined, page_size: 100 },
      }),
  })

  const qc = queryClient
  const invalidate = () => qc.invalidateQueries({ queryKey: ['documents', workspaceId] })

  const reprocess = useMutation({
    mutationFn: (id: number) =>
      api(`/api/workspaces/${workspaceId}/documents/${id}/reprocess`, { method: 'POST' }),
    onSuccess: invalidate,
  })

  const remove = useMutation({
    mutationFn: (id: number) =>
      api(`/api/workspaces/${workspaceId}/documents/${id}`, { method: 'DELETE' }),
    onSuccess: invalidate,
  })

  async function onUpload(e: FormEvent) {
    e.preventDefault()
    const files = fileRef.current?.files
    if (!files || files.length === 0) return
    setUploading(true)
    setUploadErr(null)
    setUploadMsgs([])
    try {
      const fd = new FormData()
      for (const f of Array.from(files)) fd.append('files', f)
      const res = await api<{ results: UploadResult[] }>(
        `/api/workspaces/${workspaceId}/documents`,
        { method: 'POST', formData: fd },
      )
      setUploadMsgs(
        res.results.map((r) =>
          r.ok
            ? `✓ ${r.document?.title ?? r.document?.filename} (${r.document?.chunk_count ?? '?'} chunks)`
            : `✗ ${r.filename}: ${r.error}`,
        ),
      )
      if (fileRef.current) fileRef.current.value = ''
      await invalidate()
    } catch (err) {
      setUploadErr(err)
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">Documents</h1>
        <p className="text-sm text-muted-foreground">
          PDF / DOCX / TXT / MD — parsed, chunked, embedded and indexed per workspace.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Upload className="h-4 w-4 text-primary" /> Upload
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={onUpload} className="flex flex-wrap items-center gap-3">
            <input
              ref={fileRef}
              type="file"
              multiple
              accept=".pdf,.docx,.txt,.md"
              className="text-sm file:mr-3 file:rounded-md file:border-0 file:bg-primary file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-primary-foreground hover:file:bg-primary/90"
            />
            <Button type="submit" disabled={uploading}>
              {uploading ? 'Uploading & indexing…' : 'Upload & index'}
            </Button>
            <span className="text-xs text-muted-foreground">
              Indexing embeds chunks (first run may take ~1 min, models load offline).
            </span>
          </form>
          {uploadErr ? <ErrorBanner error={uploadErr} className="mt-3" /> : null}
          {uploadMsgs.length > 0 && (
            <div className="mt-3 space-y-1 rounded-md bg-muted/50 p-3 text-sm">
              {uploadMsgs.map((m, i) => (
                <div key={i}>{m}</div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            className="w-64 pl-8"
            placeholder="Search title or filename…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
        <select
          className="h-9 rounded-md border border-input bg-background px-2 text-sm"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="">Any status</option>
          <option value="processed">Processed</option>
          <option value="pending">Pending</option>
          <option value="error">Error</option>
        </select>
        {data && (
          <span className="text-sm text-muted-foreground">{data.total} document(s)</span>
        )}
      </div>

      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <LoadingBlock label="Loading documents…" />
          ) : error ? (
            <ErrorBanner error={error} className="m-4" />
          ) : !data || data.items.length === 0 ? (
            <EmptyState title="No documents" hint="Upload a PDF, DOCX, TXT or Markdown file to get started." />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Title</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Year</TableHead>
                  <TableHead>Pages</TableHead>
                  <TableHead>Chunks</TableHead>
                  <TableHead>Size</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Added</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((d) => (
                  <TableRow key={d.id}>
                    <TableCell>
                      <div className="max-w-[280px] truncate font-medium" title={d.title}>
                        {d.title}
                      </div>
                      <div className="max-w-[280px] truncate text-xs text-muted-foreground" title={d.filename}>
                        {d.filename}
                      </div>
                    </TableCell>
                    <TableCell className="text-sm text-muted-foreground">{d.doc_type ?? '—'}</TableCell>
                    <TableCell className="text-sm">{d.publication_year ?? '—'}</TableCell>
                    <TableCell className="text-sm">{d.page_count ?? '—'}</TableCell>
                    <TableCell className="text-sm">{d.chunk_count ?? '—'}</TableCell>
                    <TableCell className="text-sm">{fmtBytes(d.file_size)}</TableCell>
                    <TableCell>
                      <Badge variant={statusVariant(d.status)}>{d.status}</Badge>
                      {d.error_message && (
                        <div className="max-w-[160px] truncate text-xs text-destructive" title={d.error_message}>
                          {d.error_message}
                        </div>
                      )}
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">{fmtDate(d.created_at)}</TableCell>
                    <TableCell className="text-right">
                      <div className="flex justify-end gap-1">
                        <Button
                          variant="ghost"
                          size="icon"
                          title="View sections"
                          onClick={() => setSectionsDoc(d)}
                        >
                          <Eye className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          title="Reprocess"
                          disabled={reprocess.isPending}
                          onClick={() => reprocess.mutate(d.id)}
                        >
                          <RefreshCw className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          title="Delete"
                          disabled={remove.isPending}
                          onClick={() => {
                            if (window.confirm(`Delete “${d.title}”? This also drops its index entries.`))
                              remove.mutate(d.id)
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

      {(reprocess.error || remove.error) && (
        <ErrorBanner error={reprocess.error ?? remove.error} />
      )}

      <SectionsDialog doc={sectionsDoc} workspaceId={workspaceId} onClose={() => setSectionsDoc(null)} />
    </div>
  )
}

function SectionsDialog({
  doc,
  workspaceId,
  onClose,
}: {
  doc: DocumentSummary | null
  workspaceId: number
  onClose: () => void
}) {
  const { data, isLoading, error } = useQuery({
    queryKey: ['sections', workspaceId, doc?.id],
    queryFn: () =>
      api<SectionOut[]>(`/api/workspaces/${workspaceId}/documents/${doc!.id}/sections`),
    enabled: doc != null,
  })

  return (
    <Dialog open={doc != null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>{doc?.title ?? 'Sections'}</DialogTitle>
        </DialogHeader>
        {isLoading && <LoadingBlock />}
        {error && <ErrorBanner error={error} />}
        {data && (
          <div className="space-y-2">
            {data.length === 0 && (
              <p className="text-sm text-muted-foreground">No structural sections extracted.</p>
            )}
            {data.map((s) => (
              <div key={s.id} className="rounded-md border border-border p-3">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium">{s.heading ?? '(no heading)'}</span>
                  <span className="text-xs text-muted-foreground">
                    {s.page_start != null ? `p. ${s.page_start}` : ''}
                    {s.level != null ? ` · level ${s.level}` : ''}
                  </span>
                </div>
                {s.text_excerpt && (
                  <p className="mt-1 line-clamp-3 text-xs text-muted-foreground">{s.text_excerpt}</p>
                )}
              </div>
            ))}
          </div>
        )}
        <div className="flex justify-end">
          <Button variant="outline" size="sm" onClick={onClose}>
            Close
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">
          Full text:{' '}
          <button
            className="text-primary hover:underline"
            onClick={() =>
              doc &&
              downloadFile(
                `/api/workspaces/${workspaceId}/documents/${doc.id}/file`,
                doc.filename,
              ).catch((e) => window.alert(errorMessage(e)))
            }
          >
            download original file
          </button>
        </p>
      </DialogContent>
    </Dialog>
  )
}
