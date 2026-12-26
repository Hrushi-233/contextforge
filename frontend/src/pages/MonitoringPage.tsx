import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, MessageSquarePlus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ErrorBanner } from '@/components/ErrorBanner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label, Textarea } from '@/components/ui/input'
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
import { useWorkspaceId } from '@/lib/auth'
import type { Feedback, Trace } from '@/lib/types'
import { fmtDate, fmtMs } from '@/lib/utils'

interface Summary {
  window_days: number
  requests: number
  errors: number
  avg_latency_ms: number | null
  p95_latency_ms: number | null
  total_tokens: { input: number; output: number }
  cost_estimate_usd: number
  cost_note: string
  citation_failures: number
  retrieval_strategy_breakdown: Record<string, number>
  prompt_version_breakdown: Record<string, number>
  avg_retrieved_count: number
}

interface TracePage {
  total: number
  page: number
  page_size: number
  items: Trace[]
}

export function MonitoringPage() {
  const workspaceId = useWorkspaceId()
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [days, setDays] = useState(7)

  const { data: summary, isLoading: sumLoading } = useQuery({
    queryKey: ['monitoring-summary', workspaceId, days],
    queryFn: () => api<Summary>(`/api/workspaces/${workspaceId}/monitoring/summary`, { query: { days } }),
  })

  const { data: traces, isLoading: traceLoading } = useQuery({
    queryKey: ['traces', workspaceId, page],
    queryFn: () =>
      api<TracePage>(`/api/workspaces/${workspaceId}/traces`, { query: { page, page_size: 25 } }),
  })

  // latency trend (chronological, oldest first) from the loaded trace pages
  const trend = [...(traces?.items ?? [])]
    .filter((t) => t.latency_ms != null && t.created_at)
    .reverse()
    .map((t, i) => ({
      i: i + 1,
      latency: t.latency_ms ?? 0,
      at: t.created_at ? new Date(t.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '',
    }))

  const breakdown = summary
    ? Object.entries(summary.retrieval_strategy_breakdown).map(([name, count]) => ({ name, count }))
    : []

  const totalPages = traces ? Math.max(1, Math.ceil(traces.total / traces.page_size)) : 1

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold">Monitoring</h1>
          <p className="text-sm text-muted-foreground">
            Execution traces, latency percentiles and feedback — computed from real requests.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Label className="text-xs text-muted-foreground">window</Label>
          <select
            className="h-8 rounded-md border border-input bg-background px-2 text-sm"
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
          >
            {[1, 7, 30].map((d) => (
              <option key={d} value={d}>
                {d} day(s)
              </option>
            ))}
          </select>
        </div>
      </div>

      {sumLoading && <LoadingBlock />}

      {summary && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="Requests" value={String(summary.requests)} sub={`${summary.errors} errors`} />
          <Stat
            label="Avg / P95 latency"
            value={`${fmtMs(summary.avg_latency_ms)} / ${fmtMs(summary.p95_latency_ms)}`}
            sub={`${summary.avg_retrieved_count} passages avg`}
          />
          <Stat
            label="Tokens (in/out)"
            value={`${summary.total_tokens.input} / ${summary.total_tokens.output}`}
            sub={summary.cost_note}
          />
          <Stat
            label="Citation failures"
            value={String(summary.citation_failures)}
            sub={`cost est. $${summary.cost_estimate_usd}`}
          />
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <Activity className="h-4 w-4 text-primary" /> Latency per request
            </CardTitle>
            <CardDescription>Most recent {trend.length} traced request(s) this page</CardDescription>
          </CardHeader>
          <CardContent className="h-56">
            {trend.length === 0 ? (
              <p className="pt-16 text-center text-sm text-muted-foreground">No latency data yet.</p>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trend}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e9d7bc" />
                  <XAxis dataKey="at" tick={{ fontSize: 10, fill: '#6b5b4e' }} />
                  <YAxis tick={{ fontSize: 10, fill: '#6b5b4e' }} width={44} />
                  <Tooltip
                    contentStyle={{ background: '#fffbf2', border: '1px solid #e9d7bc', fontSize: 12 }}
                    formatter={(v) => [fmtMs(Number(v)), 'latency']}
                  />
                  <Line type="monotone" dataKey="latency" stroke="#d6452c" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Strategy usage ({summary?.window_days ?? days}d)</CardTitle>
            <CardDescription>Traces grouped by retrieval strategy</CardDescription>
          </CardHeader>
          <CardContent className="h-56">
            {breakdown.length === 0 ? (
              <p className="pt-16 text-center text-sm text-muted-foreground">No traces yet.</p>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={breakdown}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e9d7bc" />
                  <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#6b5b4e' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: '#6b5b4e' }} width={32} />
                  <Tooltip
                    contentStyle={{ background: '#fffbf2', border: '1px solid #e9d7bc', fontSize: 12 }}
                  />
                  <Bar dataKey="count" fill="#f08a24" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Execution traces</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          {traceLoading ? (
            <LoadingBlock />
          ) : !traces || traces.items.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">No traces recorded yet.</p>
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Time</TableHead>
                    <TableHead>Workflow</TableHead>
                    <TableHead>Strategy</TableHead>
                    <TableHead>Passages</TableHead>
                    <TableHead>Latency</TableHead>
                    <TableHead>Citation fails</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Trace</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {traces.items.map((t) => (
                    <TableRow key={t.id ?? t.trace_id}>
                      <TableCell className="text-xs text-muted-foreground">{fmtDate(t.created_at)}</TableCell>
                      <TableCell className="text-sm">{t.workflow ?? '—'}</TableCell>
                      <TableCell className="text-sm">{t.retrieval_strategy ?? '—'}</TableCell>
                      <TableCell className="text-sm">{t.retrieved_count ?? '—'}</TableCell>
                      <TableCell className="text-sm">{fmtMs(t.latency_ms)}</TableCell>
                      <TableCell className="text-sm">
                        {t.citation_failures ? (
                          <span className="text-destructive">{t.citation_failures}</span>
                        ) : (
                          0
                        )}
                      </TableCell>
                      <TableCell>
                        <Badge variant={t.status === 'error' ? 'destructive' : t.status === 'abstained' ? 'warning' : 'success'}>
                          {t.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="font-mono text-xs text-muted-foreground">{t.trace_id}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              <div className="flex items-center justify-between border-t border-border px-4 py-2 text-sm">
                <span className="text-muted-foreground">
                  {traces.total} trace(s) · page {page} / {totalPages}
                </span>
                <div className="flex gap-1">
                  <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                    Prev
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <FeedbackForm
        onDone={() => queryClient.invalidateQueries({ queryKey: ['traces', workspaceId] })}
      />
    </div>
  )
}

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <Card>
      <CardContent className="p-4">
        <div className="text-xs uppercase tracking-wide text-muted-foreground">{label}</div>
        <div className="mt-1 truncate text-lg font-semibold" title={value}>
          {value}
        </div>
        {sub && <div className="truncate text-[11px] text-muted-foreground" title={sub}>{sub}</div>}
      </CardContent>
    </Card>
  )
}

function FeedbackForm({ onDone }: { onDone: () => void }) {
  const workspaceId = useWorkspaceId()
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({
    answer_usefulness: '',
    citation_usefulness: '',
    retrieval_relevance: '',
    comment: '',
  })
  const [error, setError] = useState<unknown>(null)
  const [done, setDone] = useState(false)

  const submit = useMutation({
    mutationFn: () =>
      api<Feedback>(`/api/workspaces/${workspaceId}/feedback`, {
        method: 'POST',
        body: {
          category: 'general',
          answer_usefulness: form.answer_usefulness ? Number(form.answer_usefulness) : null,
          citation_usefulness: form.citation_usefulness ? Number(form.citation_usefulness) : null,
          retrieval_relevance: form.retrieval_relevance ? Number(form.retrieval_relevance) : null,
          comment: form.comment || null,
        },
      }),
    onSuccess: () => {
      setDone(true)
      setError(null)
      onDone()
    },
    onError: setError,
  })

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    submit.mutate()
  }

  if (!open) {
    return (
      <Button variant="outline" onClick={() => setOpen(true)}>
        <MessageSquarePlus className="h-4 w-4" /> Leave feedback
      </Button>
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">Feedback (1–5, stored per workspace)</CardTitle>
      </CardHeader>
      <CardContent>
        {done ? (
          <p className="text-sm text-success">Thanks — feedback recorded.</p>
        ) : (
          <form onSubmit={onSubmit} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3">
              {(
                [
                  ['answer_usefulness', 'Answer usefulness'],
                  ['citation_usefulness', 'Citation usefulness'],
                  ['retrieval_relevance', 'Retrieval relevance'],
                ] as const
              ).map(([key, label]) => (
                <div key={key} className="space-y-1.5">
                  <Label className="text-xs">{label}</Label>
                  <select
                    className="h-9 w-full rounded-md border border-input bg-background px-2 text-sm"
                    value={form[key]}
                    onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
                  >
                    <option value="">—</option>
                    {[1, 2, 3, 4, 5].map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs">Comment</Label>
              <Textarea
                value={form.comment}
                onChange={(e) => setForm((f) => ({ ...f, comment: e.target.value }))}
                placeholder="What worked, what didn't…"
              />
            </div>
            <ErrorBanner error={error} />
            <div className="flex gap-2">
              <Button size="sm" disabled={submit.isPending}>
                Submit
              </Button>
              <Button size="sm" variant="ghost" type="button" onClick={() => setOpen(false)}>
                Cancel
              </Button>
            </div>
          </form>
        )}
      </CardContent>
    </Card>
  )
}
