import { useQuery } from '@tanstack/react-query'
import { Activity, ArrowRight, FileText, FlaskConical, MessageSquare, Server } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ErrorBanner } from '@/components/ErrorBanner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { LoadingBlock } from '@/components/ui/switch'
import { api } from '@/lib/api'
import { useWorkspaceId } from '@/lib/auth'
import type { Dashboard } from '@/lib/types'
import { fmtDate, fmtMs } from '@/lib/utils'

export function DashboardPage() {
  const workspaceId = useWorkspaceId()
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['dashboard', workspaceId],
    queryFn: () => api<Dashboard>(`/api/workspaces/${workspaceId}/dashboard`),
  })

  if (isLoading) return <LoadingBlock />
  if (error) return <ErrorBanner error={error} />
  if (!data) return null

  const stats = [
    { label: 'Documents', value: data.total_documents, sub: `${data.processed_documents} processed`, to: '/documents' },
    { label: 'Indexed chunks', value: data.indexed_chunks, sub: 'FAISS + BM25', to: '/retrieval' },
    { label: 'Conversations', value: data.research_conversations, sub: `${data.assistant_messages} answers`, to: '/research' },
    { label: 'Surveys', value: data.generated_surveys, sub: `${data.generated_reports} reports`, to: '/surveys' },
    { label: 'Evaluation runs', value: data.evaluation_runs, sub: '50-case dataset', to: '/evaluation' },
  ]

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold">Dashboard</h1>
          <p className="text-sm text-muted-foreground">Real workspace counters — nothing fabricated.</p>
        </div>
        <Button variant="outline" size="sm" onClick={() => refetch()}>
          Refresh
        </Button>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-5">
        {stats.map((s) => (
          <Link key={s.label} to={s.to}>
            <Card className="transition-colors hover:border-primary/50">
              <CardContent className="p-4">
                <div className="text-xs uppercase tracking-wide text-muted-foreground">{s.label}</div>
                <div className="mt-1 text-2xl font-semibold">{s.value}</div>
                <div className="text-xs text-muted-foreground">{s.sub}</div>
              </CardContent>
            </Card>
          </Link>
        ))}
      </div>

      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-primary" /> Recent activity
            </CardTitle>
            <CardDescription>Latest workflow traces in this workspace</CardDescription>
          </div>
          <Button asChild variant="ghost" size="sm">
            <Link to="/monitoring">
              All traces <ArrowRight className="h-4 w-4" />
            </Link>
          </Button>
        </CardHeader>
        <CardContent>
          {data.recent_activity.length === 0 ? (
            <p className="py-6 text-center text-sm text-muted-foreground">
              No activity yet — upload documents and ask a question.
            </p>
          ) : (
            <div className="space-y-1">
              {data.recent_activity.map((a, i) => (
                <div
                  key={i}
                  className="flex items-center justify-between gap-3 rounded-md px-2 py-1.5 text-sm hover:bg-muted/50"
                >
                  <div className="flex items-center gap-2">
                    {a.kind.includes('eval') ? (
                      <FlaskConical className="h-3.5 w-3.5 text-muted-foreground" />
                    ) : a.kind.includes('research') ? (
                      <MessageSquare className="h-3.5 w-3.5 text-muted-foreground" />
                    ) : (
                      <Server className="h-3.5 w-3.5 text-muted-foreground" />
                    )}
                    <span>{a.kind}</span>
                    <Badge variant={a.status === 'error' ? 'destructive' : a.status === 'abstained' ? 'warning' : 'success'}>
                      {a.status}
                    </Badge>
                    {a.strategy && <Badge variant="outline">{a.strategy}</Badge>}
                  </div>
                  <div className="flex items-center gap-4 text-xs text-muted-foreground">
                    {a.citation_failures != null && a.citation_failures > 0 && (
                      <span className="text-destructive">{a.citation_failures} citation failures</span>
                    )}
                    <span>{fmtMs(a.latency_ms)}</span>
                    <span>{fmtDate(a.created_at)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-primary" /> Quick start
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          <Button asChild size="sm" variant="secondary">
            <Link to="/documents">Upload documents</Link>
          </Button>
          <Button asChild size="sm" variant="secondary">
            <Link to="/research">Ask a research question</Link>
          </Button>
          <Button asChild size="sm" variant="secondary">
            <Link to="/retrieval">Compare retrieval strategies</Link>
          </Button>
          <Button asChild size="sm" variant="secondary">
            <Link to="/evaluation">Run the 50-case evaluation</Link>
          </Button>
        </CardContent>
      </Card>
    </div>
  )
}
