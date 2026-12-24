import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Send, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { ErrorBanner } from '@/components/ErrorBanner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Label, Textarea } from '@/components/ui/input'
import { EmptyState, LoadingBlock, Spinner } from '@/components/ui/switch'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { api } from '@/lib/api'
import { useWorkspaceId } from '@/lib/auth'
import type { Conversation, Message, QueryResponse, StrategyInfo } from '@/lib/types'
import { cn, fmtMs } from '@/lib/utils'

export function ResearchPage() {
  const workspaceId = useWorkspaceId()
  const queryClient = useQueryClient()

  const [activeId, setActiveId] = useState<number | null>(null)
  const [input, setInput] = useState('')
  const [strategy, setStrategy] = useState('hybrid_rerank')
  const [topK, setTopK] = useState('5')
  const [lastResponse, setLastResponse] = useState<QueryResponse | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  const { data: strategies } = useQuery({
    queryKey: ['strategies', workspaceId],
    queryFn: () => api<{ strategies: StrategyInfo[] }>(`/api/workspaces/${workspaceId}/retrieval/strategies`),
    staleTime: 300_000,
  })

  const { data: conversations, isLoading: convLoading } = useQuery({
    queryKey: ['conversations', workspaceId],
    queryFn: () => api<Conversation[]>(`/api/workspaces/${workspaceId}/conversations`),
  })

  const { data: thread, isLoading: threadLoading } = useQuery({
    queryKey: ['messages', workspaceId, activeId],
    queryFn: () =>
      api<{ conversation: Conversation; messages: Message[] }>(
        `/api/workspaces/${workspaceId}/conversations/${activeId}/messages`,
      ),
    enabled: activeId != null,
  })

  const send = useMutation({
    mutationFn: (text: string) =>
      api<QueryResponse>(`/api/workspaces/${workspaceId}/query`, {
        method: 'POST',
        body: {
          query: text,
          conversation_id: activeId,
          retrieval_strategy: strategy,
          top_k: Number(topK),
        },
      }),
    onSuccess: (res) => {
      setLastResponse(res)
      setInput('')
      const cid = res.conversation.id
      if (activeId !== cid) setActiveId(cid)
      queryClient.invalidateQueries({ queryKey: ['conversations', workspaceId] })
      queryClient.invalidateQueries({ queryKey: ['messages', workspaceId, cid] })
    },
  })

  const removeConv = useMutation({
    mutationFn: (id: number) =>
      api(`/api/workspaces/${workspaceId}/conversations/${id}`, { method: 'DELETE' }),
    onSuccess: (_, id) => {
      if (activeId === id) setActiveId(null)
      queryClient.invalidateQueries({ queryKey: ['conversations', workspaceId] })
    },
  })

  const messages = useMemo(() => thread?.messages ?? [], [thread])
  const activeConv = conversations?.find((c) => c.id === activeId)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, send.isPending])

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    const text = input.trim()
    if (!text || send.isPending) return
    send.mutate(text)
  }

  return (
    <div className="grid h-[calc(100vh-6.5rem)] grid-cols-[240px_1fr] gap-4">
      {/* conversations sidebar */}
      <Card className="flex min-h-0 flex-col">
        <CardHeader className="flex-row items-center justify-between pb-2">
          <CardTitle className="text-sm">Conversations</CardTitle>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              setActiveId(null)
              setLastResponse(null)
              setInput('')
            }}
          >
            <Plus className="h-3.5 w-3.5" /> New
          </Button>
        </CardHeader>
        <CardContent className="flex-1 space-y-1 overflow-y-auto p-2">
          {convLoading && <LoadingBlock />}
          {conversations?.length === 0 && (
            <p className="px-2 py-4 text-xs text-muted-foreground">No chats yet.</p>
          )}
          {conversations?.map((c) => (
            <div
              key={c.id}
              className={cn(
                'group flex cursor-pointer items-center justify-between rounded-md px-2 py-1.5 text-sm',
                activeId === c.id ? 'bg-primary/15 text-primary' : 'hover:bg-accent',
              )}
              onClick={() => setActiveId(c.id)}
            >
              <span className="truncate" title={c.title}>
                {c.title}
              </span>
              <button
                className="hidden group-hover:block"
                title="Delete conversation"
                onClick={(e) => {
                  e.stopPropagation()
                  if (window.confirm('Delete this conversation?')) removeConv.mutate(c.id)
                }}
              >
                <Trash2 className="h-3.5 w-3.5 text-muted-foreground hover:text-destructive" />
              </button>
            </div>
          ))}
        </CardContent>
      </Card>

      {/* chat area */}
      <div className="flex min-h-0 flex-col gap-3">
        <Card className="flex min-h-0 flex-1 flex-col">
          <CardHeader className="flex-row items-center justify-between border-b border-border pb-3">
            <CardTitle className="text-sm">
              {activeConv?.title ?? 'New research chat'}
            </CardTitle>
            <div className="flex items-center gap-2">
              <Badge variant="secondary">strategy</Badge>
              <Select value={strategy} onValueChange={setStrategy}>
                <SelectTrigger className="h-8 w-48 text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {(strategies?.strategies ?? []).map((s) => (
                    <SelectItem key={s.id} value={s.id}>
                      {s.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Label className="text-xs text-muted-foreground">top-k</Label>
              <select
                className="h-8 rounded-md border border-input bg-background px-1.5 text-xs"
                value={topK}
                onChange={(e) => setTopK(e.target.value)}
              >
                {['3', '5', '8', '10'].map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
            </div>
          </CardHeader>

          <CardContent className="flex-1 space-y-4 overflow-y-auto p-4">
            {activeId == null && messages.length === 0 && !send.isPending && (
              <EmptyState
                title="Ask a research question"
                hint="Answers cite retrieved passages with validated [Source N] markers. No API key → mock LLM mode, clearly labelled."
              />
            )}
            {activeId != null && threadLoading && <LoadingBlock label="Loading thread…" />}

            {messages.map((m) => (
              <MessageBubble key={m.id} m={m} />
            ))}

            {/* live response extras (plan, citations, evidence) */}
            {lastResponse && messages[messages.length - 1]?.id === lastResponse.message.id && (
              <ResponseExtras res={lastResponse} />
            )}

            {send.isPending && (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Spinner /> Planning → retrieving → generating → validating citations…
              </div>
            )}
            {send.isError && <ErrorBanner error={send.error} />}
            <div ref={bottomRef} />
          </CardContent>
        </Card>

        <form onSubmit={onSubmit} className="flex items-end gap-2">
          <Textarea
            className="min-h-[52px] flex-1 resize-none"
            placeholder="e.g. What latency and recall trade-offs do the evaluation results show?"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                onSubmit(e)
              }
            }}
          />
          <Button type="submit" disabled={send.isPending || !input.trim()} className="h-[52px]">
            <Send className="h-4 w-4" /> Ask
          </Button>
        </form>
      </div>
    </div>
  )
}

function MessageBubble({ m }: { m: Message }) {
  const isUser = m.role === 'user'
  return (
    <div className={cn('flex', isUser ? 'justify-end' : 'justify-start')}>
      <div
        className={cn(
          'max-w-[85%] rounded-xl px-4 py-3 text-sm',
          isUser ? 'bg-primary text-primary-foreground' : 'border border-border bg-muted/40',
        )}
      >
        {!isUser && (
          <div className="mb-1.5 flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
            <Badge variant={m.abstained ? 'warning' : 'success'} className="text-[10px]">
              {m.abstained ? 'abstained' : 'answered'}
            </Badge>
            {m.provider && <Badge variant="outline" className="text-[10px]">{m.provider}</Badge>}
            {m.retrieval_strategy && (
              <Badge variant="outline" className="text-[10px]">{m.retrieval_strategy}</Badge>
            )}
            {m.latency_ms != null && <span>{fmtMs(m.latency_ms)}</span>}
            {m.retrieved_count != null && <span>{m.retrieved_count} passages</span>}
          </div>
        )}
        <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>

        {!isUser && m.citations.length > 0 && (
          <div className="mt-3 space-y-1.5 border-t border-border pt-2">
            {m.citations.map((c) => (
              <div key={c.id} className="text-xs">
                <span
                  className={cn(
                    'mr-1.5 font-medium',
                    c.is_valid === 1 ? 'text-success' : c.is_valid === 0 ? 'text-destructive' : 'text-warning',
                  )}
                >
                  {c.source_label}
                </span>
                <span className="text-muted-foreground">
                  {c.page_number != null ? `p. ${c.page_number}` : ''}
                  {c.section_heading ? ` · ${c.section_heading}` : ''}
                  {c.is_valid === 0 ? ' · INVALID' : ''}
                </span>
                {c.quote && (
                  <div className="mt-0.5 border-l-2 border-primary/40 pl-2 text-muted-foreground">
                    “{c.quote.slice(0, 220)}
                    {c.quote.length > 220 ? '…' : ''}”
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

function ResponseExtras({ res }: { res: QueryResponse }) {
  const cr = res.citation_report
  const invalid = cr.invalid_count ?? 0
  const checks = cr.checks ?? []
  return (
    <div className="space-y-2">
      {res.plan_notes.length > 0 && (
        <details className="rounded-md border border-border px-3 py-2 text-xs">
          <summary className="cursor-pointer font-medium text-muted-foreground">Plan</summary>
          <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-muted-foreground">
            {res.plan_notes.map((n, i) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        </details>
      )}

      <details className="rounded-md border border-border px-3 py-2 text-xs">
        <summary className="cursor-pointer font-medium text-muted-foreground">
          Citations: {cr.valid_count ?? 0} valid, {invalid} invalid
          {invalid > 0 && <span className="ml-1 text-destructive">⚠</span>}
        </summary>
        <div className="mt-1.5 space-y-1">
          {checks.map((c, i) => (
            <div key={i} className="flex items-start gap-2">
              <span className={c.valid ? 'text-success' : 'text-destructive'}>
                {c.valid ? '✓' : '✗'}
              </span>
              <span className="text-muted-foreground">
                {c.marker ?? c.label ?? `check ${i}`}
                {c.notes?.length ? ` — ${c.notes.join('; ')}` : ''}
              </span>
            </div>
          ))}
          {checks.length === 0 && <span className="text-muted-foreground">No citation checks.</span>}
        </div>
      </details>

      {res.evidence.length > 0 && (
        <details className="rounded-md border border-border px-3 py-2 text-xs">
          <summary className="cursor-pointer font-medium text-muted-foreground">
            Evidence ({res.evidence.length})
          </summary>
          <div className="mt-1.5 space-y-2">
            {res.evidence.map((ev, i) => (
              <div key={i} className="rounded bg-muted/40 p-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge variant="outline" className="text-[10px]">
                    {ev.source_label ?? `Source ${i + 1}`}
                  </Badge>
                  {ev.doc_title && <span className="text-muted-foreground">{ev.doc_title}</span>}
                  {ev.page_number != null && <span className="text-muted-foreground">p. {ev.page_number}</span>}
                  {ev.rerank_score != null && (
                    <span className="text-muted-foreground">rerank {ev.rerank_score.toFixed(3)}</span>
                  )}
                </div>
                <p className="mt-1 line-clamp-4 text-muted-foreground">
                  {(ev.text ?? '').slice(0, 400)}
                </p>
              </div>
            ))}
          </div>
        </details>
      )}

      <div className="flex flex-wrap gap-2 text-[11px] text-muted-foreground">
        <span>intent: {res.intent ?? '—'}</span>
        <span>workflow: {fmtMs(res.workflow_latency_ms)}</span>
        {res.provider?.mocked && <span className="text-warning">mock provider</span>}
        {res.tool_calls.map((t, i) => (
          <Badge key={i} variant="outline" className="text-[10px]">
            {t.name} {t.ok === false ? '✗' : '✓'} {t.latency_ms != null ? fmtMs(t.latency_ms) : ''}
          </Badge>
        ))}
        {res.generation_warnings.map((w, i) => (
          <span key={i} className="text-warning">
            ⚠ {w}
          </span>
        ))}
      </div>
    </div>
  )
}
