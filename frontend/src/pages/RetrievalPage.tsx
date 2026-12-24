import { useQuery } from '@tanstack/react-query'
import { FlaskConical } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { ErrorBanner } from '@/components/ErrorBanner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label, Textarea } from '@/components/ui/input'
import { LoadingBlock, Spinner } from '@/components/ui/switch'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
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
import type { RetrievalResponse, StrategyInfo } from '@/lib/types'
import { fmtMs, fmtNum } from '@/lib/utils'

export function RetrievalPage() {
  const workspaceId = useWorkspaceId()
  const [query, setQuery] = useState('')
  const [strategy, setStrategy] = useState('hybrid_rerank')
  const [topK, setTopK] = useState('5')
  const [result, setResult] = useState<RetrievalResponse | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  const { data: meta } = useQuery({
    queryKey: ['strategies', workspaceId],
    queryFn: () =>
      api<{ strategies: StrategyInfo[]; defaults: Record<string, number> }>(
        `/api/workspaces/${workspaceId}/retrieval/strategies`,
      ),
    staleTime: 300_000,
  })

  async function run(e?: FormEvent) {
    e?.preventDefault()
    if (!query.trim()) return
    setBusy(true)
    setError(null)
    try {
      const res = await api<RetrievalResponse>(`/api/workspaces/${workspaceId}/retrieval`, {
        method: 'POST',
        body: { query: query.trim(), strategy, top_k: Number(topK) },
      })
      setResult(res)
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  const stages: Record<string, number> = {}
  if (result) {
    if (result.dense_latency_ms != null) stages['dense'] = result.dense_latency_ms
    if (result.sparse_latency_ms != null) stages['sparse'] = result.sparse_latency_ms
    if (result.fusion_latency_ms != null) stages['fusion'] = result.fusion_latency_ms
    if (result.rerank_latency_ms != null) stages['rerank'] = result.rerank_latency_ms
    if (result.total_latency_ms != null) stages['total'] = result.total_latency_ms
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">Retrieval Lab</h1>
        <p className="text-sm text-muted-foreground">
          Stateless experiment — every stage score (dense, sparse, RRF, rerank) and timing is shown raw.
        </p>
      </div>

      <Card>
        <CardContent className="space-y-3 pt-5">
          <div className="space-y-1.5">
            <Label>Query</Label>
            <Textarea
              placeholder="e.g. hybrid retrieval latency vs recall trade-off"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  run()
                }
              }}
            />
          </div>
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-1.5">
              <Label>Strategy</Label>
              <Select value={strategy} onValueChange={setStrategy}>
                <SelectTrigger className="w-64">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {(meta?.strategies ?? []).map((s) => (
                    <SelectItem key={s.id} value={s.id}>
                      {s.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Top-k</Label>
              <select
                className="h-9 rounded-md border border-input bg-background px-2 text-sm"
                value={topK}
                onChange={(e) => setTopK(e.target.value)}
              >
                {['3', '5', '8', '10', '20'].map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
            </div>
            <Button onClick={() => run()} disabled={busy || !query.trim()}>
              {busy ? (
                <>
                  <Spinner /> Retrieving…
                </>
              ) : (
                <>
                  <FlaskConical className="h-4 w-4" /> Run retrieval
                </>
              )}
            </Button>
            {meta?.defaults && (
              <span className="pb-1 text-xs text-muted-foreground">
                defaults: dense {meta.defaults.dense_candidates} · sparse {meta.defaults.sparse_candidates} ·
                fused {meta.defaults.fused_candidates}
              </span>
            )}
          </div>
          <ErrorBanner error={error} />
        </CardContent>
      </Card>

      {busy && <LoadingBlock label="Embedding query and searching indexes…" />}

      {result && !busy && (
        <>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Badge>{result.strategy}</Badge>
            <span className="text-muted-foreground">{result.chunks.length} chunk(s)</span>
            {Object.entries(stages).map(([k, v]) => (
              <Badge key={k} variant="outline">
                {k}: {fmtMs(v)}
              </Badge>
            ))}
            {Array.isArray(result.notes) &&
              result.notes.map((n, i) => (
                <span key={i} className="text-xs text-muted-foreground">
                  {n}
                </span>
              ))}
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="text-sm">Ranked results</CardTitle>
              <CardDescription>
                All stage scores are shown as computed — missing scores are “—”, never fabricated.
              </CardDescription>
            </CardHeader>
            <CardContent className="p-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>#</TableHead>
                    <TableHead>Document</TableHead>
                    <TableHead>Passage</TableHead>
                    <TableHead>Dense</TableHead>
                    <TableHead>Sparse</TableHead>
                    <TableHead>RRF</TableHead>
                    <TableHead>Rerank</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {result.chunks.map((c, i) => (
                    <TableRow key={c.chunk_uid ?? i}>
                      <TableCell className="text-muted-foreground">{i + 1}</TableCell>
                      <TableCell>
                        <div className="max-w-[180px] truncate text-sm" title={c.doc_title}>
                          {c.doc_title ?? `doc ${c.document_id}`}
                        </div>
                        <div className="text-xs text-muted-foreground">
                          {c.page_number != null ? `p. ${c.page_number}` : ''}
                          {c.section_heading ? ` · ${c.section_heading}` : ''}
                        </div>
                      </TableCell>
                      <TableCell>
                        <div className="max-w-[380px] line-clamp-2 text-xs text-muted-foreground">
                          {c.text ?? '—'}
                        </div>
                      </TableCell>
                      <TableCell className="text-xs">{fmtNum(c.dense_score, 3)}</TableCell>
                      <TableCell className="text-xs">{fmtNum(c.sparse_score, 3)}</TableCell>
                      <TableCell className="text-xs">{fmtNum(c.rrf_score, 4)}</TableCell>
                      <TableCell className="text-xs font-medium">{fmtNum(c.rerank_score, 3)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>

          {result.index_stats && (
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Index stats</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                {Object.entries(result.index_stats).map(([k, v]) => (
                  <Badge key={k} variant="secondary">
                    {k}: {String(v)}
                  </Badge>
                ))}
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  )
}
