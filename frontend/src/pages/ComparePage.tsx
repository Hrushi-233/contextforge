import { useQuery } from '@tanstack/react-query'
import { GitCompare } from 'lucide-react'
import { useState } from 'react'
import { ErrorBanner, errorMessage } from '@/components/ErrorBanner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import { LoadingBlock, Spinner } from '@/components/ui/switch'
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
import type { DocumentSummary, Page } from '@/lib/types'
import { cn } from '@/lib/utils'

const DIMENSIONS = [
  'objective',
  'methodology',
  'algorithms',
  'dataset',
  'metrics',
  'results',
  'limitations',
  'future_work',
]

const TITLES: Record<string, string> = {
  objective: 'Research Objective',
  methodology: 'Methodology',
  algorithms: 'Algorithms / Models',
  dataset: 'Dataset',
  metrics: 'Evaluation Metrics',
  results: 'Reported Results',
  limitations: 'Limitations',
  future_work: 'Future Work',
}

interface CompareResult {
  documents: { id: number; title: string; filename?: string }[]
  dimensions: string[]
  dimension_titles: Record<string, string>
  table: {
    dimension: string
    title: string
    cells: { value: string; sources: string[]; metric_type: string | null }[]
  }[]
  warnings: string[]
  notes: string[]
  provider: string
}

export function ComparePage() {
  const workspaceId = useWorkspaceId()
  const [selected, setSelected] = useState<number[]>([])
  const [dims, setDims] = useState<string[]>([...DIMENSIONS])
  const [focusQuery, setFocusQuery] = useState('')
  const [result, setResult] = useState<CompareResult | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [exporting, setExporting] = useState<string | null>(null)

  const { data: docs, isLoading } = useQuery({
    queryKey: ['documents', workspaceId, '', '', 100],
    queryFn: () =>
      api<Page<DocumentSummary>>(`/api/workspaces/${workspaceId}/documents`, {
        query: { page_size: 100 },
      }),
  })

  function toggleDoc(id: number) {
    setSelected((prev) =>
      prev.includes(id)
        ? prev.filter((x) => x !== id)
        : prev.length >= 10
          ? prev
          : [...prev, id],
    )
  }

  function toggleDim(d: string) {
    setDims((prev) => (prev.includes(d) ? prev.filter((x) => x !== d) : [...prev, d]))
  }

  async function run() {
    setBusy(true)
    setError(null)
    try {
      const res = await api<CompareResult>(`/api/workspaces/${workspaceId}/compare`, {
        method: 'POST',
        body: {
          document_ids: selected,
          dimensions: dims,
          query: focusQuery.trim() || null,
        },
      })
      setResult(res)
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  async function exportAs(format: string) {
    if (!result) return
    setExporting(format)
    try {
      await postDownload(
        `/api/workspaces/${workspaceId}/compare/export`,
        { ...result, format, title: 'Document comparison' },
        `comparison.${format}`,
      )
    } catch (err) {
      window.alert(errorMessage(err))
    } finally {
      setExporting(null)
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">Compare documents</h1>
        <p className="text-sm text-muted-foreground">
          Per-document evidence extraction across dimensions — missing values stay “Not Reported”,
          metric types are never merged.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">1 · Pick 2–10 documents ({selected.length})</CardTitle>
          </CardHeader>
          <CardContent className="max-h-72 space-y-1 overflow-y-auto">
            {isLoading && <LoadingBlock />}
            {docs?.items.map((d) => (
              <label
                key={d.id}
                className={cn(
                  'flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-accent',
                  selected.includes(d.id) && 'bg-primary/10',
                )}
              >
                <input
                  type="checkbox"
                  checked={selected.includes(d.id)}
                  onChange={() => toggleDoc(d.id)}
                  className="accent-primary"
                />
                <span className="truncate">{d.title}</span>
              </label>
            ))}
            {docs?.items.length === 0 && (
              <p className="text-sm text-muted-foreground">No documents — upload some first.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm">2 · Dimensions & focus</CardTitle>
            <CardDescription>Uncheck anything you don't need.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-2 gap-1.5">
              {DIMENSIONS.map((d) => (
                <label key={d} className="flex cursor-pointer items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={dims.includes(d)}
                    onChange={() => toggleDim(d)}
                    className="accent-primary"
                  />
                  {TITLES[d]}
                </label>
              ))}
            </div>
            <div className="space-y-1.5">
              <Label>Focus question (optional)</Label>
              <Input
                placeholder="e.g. How do the papers report retrieval latency?"
                value={focusQuery}
                onChange={(e) => setFocusQuery(e.target.value)}
              />
            </div>
            <Button
              onClick={run}
              disabled={busy || selected.length < 2 || dims.length === 0}
            >
              {busy ? (
                <>
                  <Spinner /> Gathering evidence…
                </>
              ) : (
                <>
                  <GitCompare className="h-4 w-4" /> Compare
                </>
              )}
            </Button>
            <ErrorBanner error={error} />
          </CardContent>
        </Card>
      </div>

      {result && (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary">provider: {result.provider}</Badge>
            {(['csv', 'md', 'pdf'] as const).map((f) => (
              <Button
                key={f}
                variant="outline"
                size="sm"
                disabled={exporting != null}
                onClick={() => exportAs(f)}
              >
                {exporting === f ? <Spinner /> : null} Export {f.toUpperCase()}
              </Button>
            ))}
          </div>

          {result.warnings.length > 0 && (
            <Card className="border-warning/40">
              <CardContent className="space-y-1 p-3 text-xs text-warning">
                {result.warnings.map((w, i) => (
                  <div key={i}>⚠ {w}</div>
                ))}
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <CardTitle className="text-sm">Comparison matrix</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Dimension</TableHead>
                    {result.documents.map((d) => (
                      <TableHead key={d.id}>
                        <div className="max-w-[180px] truncate" title={d.title}>
                          {d.title}
                        </div>
                      </TableHead>
                    ))}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {result.table.map((row) => (
                    <TableRow key={row.dimension}>
                      <TableCell className="font-medium">{row.title}</TableCell>
                      {row.cells.map((c, i) => (
                        <TableCell key={i} className="align-top text-xs">
                          <div>{c.value}</div>
                          {c.metric_type && (
                            <Badge variant="outline" className="mt-1 text-[10px]">
                              {c.metric_type}
                            </Badge>
                          )}
                          {c.sources.length > 0 && (
                            <div className="mt-0.5 text-muted-foreground">
                              {c.sources.join(', ')}
                            </div>
                          )}
                        </TableCell>
                      ))}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>

          <div className="space-y-0.5 text-xs text-muted-foreground">
            {result.notes.map((n, i) => (
              <div key={i}>• {n}</div>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
