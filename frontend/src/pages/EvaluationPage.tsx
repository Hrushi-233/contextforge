import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FlaskConical, Play, TrendingUp } from 'lucide-react'
import { useState } from 'react'
import { ErrorBanner, errorMessage } from '@/components/ErrorBanner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/input'
import { LoadingBlock, Spinner } from '@/components/ui/switch'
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
import type { EvalRun } from '@/lib/types'
import { cn, fmtDate } from '@/lib/utils'

const ALL_STRATEGIES = ['dense', 'sparse', 'hybrid', 'hybrid_rerank']

/** Flatten nested aggregate metrics into rows: path → value. */
function flattenMetrics(obj: unknown, prefix = ''): { path: string; value: number }[] {
  const out: { path: string; value: number }[] = []
  if (obj == null || typeof obj !== 'object') return out
  for (const [k, v] of Object.entries(obj as Record<string, unknown>)) {
    const path = prefix ? `${prefix} · ${k}` : k
    if (typeof v === 'number') out.push({ path, value: v })
    else if (v && typeof v === 'object' && !Array.isArray(v)) out.push(...flattenMetrics(v, path))
  }
  return out
}

export function EvaluationPage() {
  const workspaceId = useWorkspaceId()
  const queryClient = useQueryClient()

  const [strategies, setStrategies] = useState<string[]>([...ALL_STRATEGIES])
  const [promptVersion, setPromptVersion] = useState('v1')
  const [limit, setLimit] = useState('50')
  const [includeGen, setIncludeGen] = useState(true)
  const [selectedRun, setSelectedRun] = useState<number | null>(null)
  const [error, setError] = useState<unknown>(null)

  const { data: runs, isLoading } = useQuery({
    queryKey: ['eval-runs', workspaceId],
    queryFn: () => api<EvalRun[]>(`/api/workspaces/${workspaceId}/evaluation/runs`),
    refetchInterval: (q) => {
      const rows = q.state.data as EvalRun[] | undefined
      return rows?.some((r) => r.status === 'queued' || r.status === 'running') ? 3000 : false
    },
  })

  const { data: runDetail, isLoading: detailLoading } = useQuery({
    queryKey: ['eval-run', workspaceId, selectedRun],
    queryFn: () => api<EvalRun & { results: unknown[] }>(`/api/workspaces/${workspaceId}/evaluation/runs/${selectedRun}`),
    enabled: selectedRun != null,
  })

  const { data: failures } = useQuery({
    queryKey: ['eval-results', workspaceId, selectedRun],
    queryFn: () =>
      api<{
        case_count: number
        categories: string[]
        failure_count: number
        failures: { case_uid: string; category: string; question: string; reasons: string[]; metrics?: Record<string, unknown> }[]
      }>(`/api/workspaces/${workspaceId}/evaluation/runs/${selectedRun}/results`),
    enabled: selectedRun != null,
  })

  const trigger = useMutation({
    mutationFn: () =>
      api<{ id: number; status: string }>(`/api/workspaces/${workspaceId}/evaluation/runs`, {
        method: 'POST',
        body: {
          strategies,
          prompt_version: promptVersion,
          limit: Number(limit) || null,
          include_generation: includeGen,
          k: 5,
        },
      }),
    onSuccess: (r) => {
      setSelectedRun(r.id)
      queryClient.invalidateQueries({ queryKey: ['eval-runs', workspaceId] })
    },
    onError: setError,
  })

  const metricRows = runDetail?.aggregate_metrics ? flattenMetrics(runDetail.aggregate_metrics) : []

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">Evaluation lab</h1>
        <p className="text-sm text-muted-foreground">
          50 labelled cases across retrieval & generation metrics — deterministic, offline, no paid
          APIs.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Play className="h-4 w-4 text-primary" /> New run
          </CardTitle>
          <CardDescription>
            Retrieval metrics always run; generation metrics use the current LLM provider (mock
            without an API key).
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-center gap-4">
            <div className="flex flex-wrap gap-3">
              {ALL_STRATEGIES.map((s) => (
                <label key={s} className="flex cursor-pointer items-center gap-1.5 text-sm">
                  <input
                    type="checkbox"
                    checked={strategies.includes(s)}
                    onChange={() =>
                      setStrategies((prev) =>
                        prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s],
                      )
                    }
                    className="accent-primary"
                  />
                  {s}
                </label>
              ))}
            </div>
            <div className="flex items-center gap-1.5">
              <Label className="text-xs text-muted-foreground">prompt</Label>
              <select
                className="h-8 rounded-md border border-input bg-background px-2 text-sm"
                value={promptVersion}
                onChange={(e) => setPromptVersion(e.target.value)}
              >
                <option value="v1">v1</option>
                <option value="v2">v2</option>
              </select>
            </div>
            <div className="flex items-center gap-1.5">
              <Label className="text-xs text-muted-foreground">case limit</Label>
              <select
                className="h-8 rounded-md border border-input bg-background px-2 text-sm"
                value={limit}
                onChange={(e) => setLimit(e.target.value)}
              >
                {['10', '25', '50'].map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </div>
            <label className="flex cursor-pointer items-center gap-1.5 text-sm">
              <input
                type="checkbox"
                checked={includeGen}
                onChange={(e) => setIncludeGen(e.target.checked)}
                className="accent-primary"
              />
              include generation metrics
            </label>
            <Button
              disabled={trigger.isPending || strategies.length === 0}
              onClick={() => {
                setError(null)
                trigger.mutate()
              }}
            >
              {trigger.isPending ? <Spinner /> : <FlaskConical className="h-4 w-4" />} Run
              evaluation
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">
            A 4-strategy, 50-case run takes ~2–10 min (embedding + optional generation). The table
            below polls while a run is active.
          </p>
          <ErrorBanner error={error ?? trigger.error} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Runs</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          {isLoading ? (
            <LoadingBlock />
          ) : !runs || runs.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">No evaluation runs yet.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>ID</TableHead>
                  <TableHead>Strategies</TableHead>
                  <TableHead>Prompt</TableHead>
                  <TableHead>Mode</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Started</TableHead>
                  <TableHead>Finished</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {runs.map((r) => (
                  <TableRow
                    key={r.id}
                    className={cn('cursor-pointer', selectedRun === r.id && 'bg-primary/10')}
                    onClick={() => setSelectedRun(r.id)}
                  >
                    <TableCell className="font-medium">#{r.id}</TableCell>
                    <TableCell className="max-w-[240px] truncate text-sm" title={r.strategy}>
                      {r.strategy}
                    </TableCell>
                    <TableCell className="text-sm">{r.prompt_version ?? '—'}</TableCell>
                    <TableCell>
                      <Badge variant={r.mode === 'mock' ? 'warning' : 'success'}>{r.mode}</Badge>
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant={
                          r.status === 'completed'
                            ? 'success'
                            : r.status === 'failed'
                              ? 'destructive'
                              : 'warning'
                        }
                      >
                        {r.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">{fmtDate(r.started_at)}</TableCell>
                    <TableCell className="text-xs text-muted-foreground">{fmtDate(r.finished_at)}</TableCell>
                    <TableCell
                      className="text-right"
                      onClick={(e: { stopPropagation: () => void }) => e.stopPropagation()}
                    >
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() =>
                          downloadFile(
                            `/api/workspaces/${workspaceId}/evaluation/runs/${r.id}/report`,
                            `eval_run_${r.id}.json`,
                            { format: 'json' },
                          ).catch((e) => window.alert(errorMessage(e)))
                        }
                      >
                        JSON
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() =>
                          window.open(
                            `/api/workspaces/${workspaceId}/evaluation/runs/${r.id}/report?format=html`,
                            '_blank',
                          )
                        }
                      >
                        HTML
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {selectedRun != null && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <TrendingUp className="h-4 w-4 text-primary" /> Run #{selectedRun} aggregates
            </CardTitle>
            {runDetail && (
              <CardDescription>
                dataset {runDetail.dataset} · model {runDetail.model ?? '—'} ·{' '}
                {(runDetail.results?.length ?? 0)} result rows
                {runDetail.error && <span className="text-destructive"> · {runDetail.error}</span>}
              </CardDescription>
            )}
          </CardHeader>
          <CardContent>
            {detailLoading && <LoadingBlock />}
            {!detailLoading && metricRows.length === 0 && (
              <p className="text-sm text-muted-foreground">No aggregate metrics yet.</p>
            )}
            {metricRows.length > 0 && (
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {metricRows.map((m) => (
                  <div
                    key={m.path}
                    className="flex items-baseline justify-between rounded-md border border-border px-3 py-2"
                  >
                    <span className="text-xs text-muted-foreground">{m.path}</span>
                    <span className="text-sm font-medium">
                      {m.value >= 100 ? Math.round(m.value) : m.value.toFixed(3)}
                      {m.path.endsWith('latency_ms') ? '' : ''}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {failures && (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">
              Failure analysis — {failures.failure_count} of {failures.case_count} cases
            </CardTitle>
            <CardDescription>
              Categories: {failures.categories.join(', ') || '—'}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {failures.failures.length === 0 ? (
              <p className="text-sm text-success">No failing cases.</p>
            ) : (
              <div className="space-y-2">
                {failures.failures.map((f, i) => (
                  <div key={`${f.case_uid}-${i}`} className="rounded-md border border-border p-3">
                    <div className="flex items-center gap-2">
                      <Badge variant="outline">{f.case_uid}</Badge>
                      <Badge variant="secondary">{f.category}</Badge>
                      {typeof f.metrics?.strategy === 'string' && (
                        <Badge variant="outline">{f.metrics.strategy as string}</Badge>
                      )}
                    </div>
                    <p className="mt-1 text-sm">{f.question}</p>
                    <ul className="mt-1 space-y-0.5 text-xs text-destructive">
                      {f.reasons.map((r, i) => (
                        <li key={i}>• {r}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
