import { useEffect, useRef } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  ArrowDown,
  ArrowRight,
  BookOpenText,
  Brain,
  CheckCircle2,
  FileText,
  FlaskConical,
  GitCompare,
  MessagesSquare,
  Puzzle,
  Search,
  Server,
  ShieldCheck,
  Sparkles,
  UploadCloud,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { CitationsArt, EvaluationArt, ForgeLogo, HeroArt, RetrievalArt } from '@/components/Art'
import { useAuth } from '@/lib/auth'

/** Fade/slide every `.reveal` child in when it scrolls into view. */
function useReveal<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  useEffect(() => {
    const root = ref.current
    if (!root) return
    const obs = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            e.target.classList.add('is-visible')
            obs.unobserve(e.target)
          }
        }
      },
      { threshold: 0.15, rootMargin: '0px 0px -40px 0px' },
    )
    root.querySelectorAll('.reveal').forEach((n) => obs.observe(n))
    return () => obs.disconnect()
  }, [])
  return ref
}

const STEPS = [
  {
    n: '01',
    icon: UploadCloud,
    title: 'Upload documents',
    body: 'Drop PDFs, Markdown or text. ContextForge parses, sections and chunk-stores every file in your workspace.',
  },
  {
    n: '02',
    icon: Search,
    title: 'Hybrid retrieval',
    body: 'FAISS vectors + BM25 keywords fuse with Reciprocal Rank Fusion, then a cross-encoder reranks the top-k. Four strategies to compare.',
  },
  {
    n: '03',
    icon: Brain,
    title: 'Reason with citations',
    body: 'Claude — or the clearly-labelled mock mode while no API key is set — answers strictly from retrieved passages with [Source N] markers.',
  },
  {
    n: '04',
    icon: ShieldCheck,
    title: 'Verify everything',
    body: 'Every quote is validated against its source chunk, and a 50-case evaluation set scores precision, recall, MRR and nDCG.',
  },
]

const FEATURE_CARDS = [
  {
    art: RetrievalArt,
    title: 'Hybrid Retrieval Lab',
    body: 'Run any query through dense, sparse or fused strategies side by side — see stage-by-stage scores, timings and the exact passages each stage returns.',
    tags: ['FAISS', 'BM25', 'RRF', 'Cross-encoder'],
  },
  {
    art: CitationsArt,
    title: 'Citations you can trust',
    body: 'Research chat validates every [Source N] quote against the chunk it claims, flagging anything the model drifted from. No unverifiable claims.',
    tags: ['Grounding', 'Quote validation', 'Evidence'],
  },
  {
    art: EvaluationArt,
    title: 'Evaluation you can measure',
    body: 'A 50-case dataset across factual, comparison, semantic, unanswerable and security questions — with failure analysis you can actually read.',
    tags: ['P@5', 'Recall', 'MRR', 'nDCG@5'],
  },
]

const MINI_FEATURES = [
  { icon: MessagesSquare, title: 'Research Chat', body: 'Multi-turn Q&A with strategy + top-k controls per conversation.' },
  { icon: BookOpenText, title: 'Literature Surveys', body: 'Structured evidence tables extracted across your corpus.' },
  { icon: FileText, title: 'Reports', body: 'Editable, exportable research reports in Markdown or PDF.' },
  { icon: GitCompare, title: 'Compare', body: 'Side-by-side matrices across strategies, models or queries.' },
  { icon: FlaskConical, title: 'Evaluation Runs', body: 'Record, re-run and diff retrieval/generation metrics over time.' },
  { icon: Server, title: 'Monitoring', body: 'Latency trends, strategy usage and full execution traces.' },
  { icon: Puzzle, title: 'MCP Server', body: 'Expose workspaces to Claude Desktop and other MCP clients.' },
  { icon: ShieldCheck, title: 'JWT + RBAC', body: 'Accounts, workspaces and per-member roles — owner/editor/viewer.' },
]

const STACK = [
  'React', 'TypeScript', 'Tailwind', 'shadcn/ui', 'Recharts', 'TanStack Query',
  'FastAPI', 'Pydantic', 'SQLAlchemy', 'Alembic', 'LangGraph',
  'FAISS', 'BM25', 'RRF', 'Cross-encoder', 'SQLite / PostgreSQL',
  'JWT', 'RBAC', 'MCP', 'Docker', 'GitHub Actions', 'Pytest',
]

const STATS = [
  { value: '50', label: 'case evaluation set' },
  { value: '4', label: 'retrieval strategies' },
  { value: '11', label: 'app pages' },
  { value: '0', label: 'paid APIs needed to run' },
]

export function LandingPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const ref = useReveal<HTMLDivElement>()
  const startTo = user ? '/dashboard' : '/register'
  const startLabel = user ? 'Open dashboard' : 'Get started'

  const startButton = (extraClass = '') => (
    <Button
      size="lg"
      className={`group gap-2 ${extraClass}`}
      onClick={() => navigate(startTo)}
    >
      {startLabel}
      <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
    </Button>
  )

  return (
    <div ref={ref} className="min-h-full">
      {/* ───────────────────────── top bar ───────────────────────── */}
      <header className="sticky top-0 z-40 border-b border-border/70 bg-background/85 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <Link to="/" className="flex items-center gap-2.5">
            <ForgeLogo className="h-9 w-9" />
            <span className="text-lg font-bold tracking-tight">
              <span className="text-foreground">Context</span>
              <span className="text-primary">Forge</span>
            </span>
          </Link>

          {/* sign up / sign in — top right */}
          <div className="flex items-center gap-2">
            {user ? (
              <Button className="group gap-2" onClick={() => navigate('/dashboard')}>
                Open dashboard
                <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
              </Button>
            ) : (
              <>
                <Button variant="ghost" asChild>
                  <Link to="/login">Sign in</Link>
                </Button>
                <Button asChild>
                  <Link to="/register">Sign up</Link>
                </Button>
              </>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6">
        {/* ───────────────────────── hero ───────────────────────── */}
        <section className="grid items-center gap-12 pb-20 pt-14 lg:grid-cols-2">
          <div>
            <span className="inline-flex items-center gap-2 rounded-full border border-primary/30 bg-primary/10 px-4 py-1.5 text-xs font-semibold tracking-wide text-primary uppercase">
              <Sparkles className="h-3.5 w-3.5" />
              Advanced RAG research assistant
            </span>

            <h1 className="mt-5 text-5xl leading-[1.05] font-bold tracking-tight text-foreground sm:text-6xl">
              Research answers you can{' '}
              <span className="cf-gradient">verify</span>.
            </h1>

            <p className="mt-5 max-w-xl text-lg leading-relaxed text-muted-foreground">
              ContextForge reads your documents, retrieves the right passages with
              hybrid search, and answers with citations you can check — then proves
              its own quality with a 50-case evaluation harness.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              {startButton('cf-pulse')}
              <Button size="lg" variant="outline" asChild>
                <a href="#guide" className="gap-2">
                  How it works
                  <ArrowDown className="h-4 w-4" />
                </a>
              </Button>
            </div>

            <p className="mt-4 text-sm text-muted-foreground">
              Free to run · no credit card · clearly-labelled mock mode until you add
              an API key.
            </p>
          </div>

          <HeroArt className="cf-float mx-auto w-full max-w-xl drop-shadow-sm" />
        </section>

        {/* ───────────────────────── stats ───────────────────────── */}
        <section className="reveal grid grid-cols-2 gap-6 border-y border-border py-8 md:grid-cols-4">
          {STATS.map((s) => (
            <div key={s.label} className="text-center">
              <div className="text-3xl font-extrabold text-primary">{s.value}</div>
              <div className="mt-1 text-sm text-muted-foreground">{s.label}</div>
            </div>
          ))}
        </section>

        {/* ───────────────────────── how it works ───────────────────────── */}
        <section id="guide" className="scroll-mt-24 py-20">
          <div className="reveal mx-auto max-w-2xl text-center">
            <span className="text-xs font-bold tracking-[0.25em] text-primary uppercase">
              How it works
            </span>
            <h2 className="mt-3 text-3xl font-bold tracking-tight text-foreground sm:text-4xl">
              From document to verified answer in four steps
            </h2>
            <p className="mt-4 text-muted-foreground">
              The same pipeline runs behind every page of the app — this is your map.
            </p>
          </div>

          <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map((step, i) => {
              const Icon = step.icon
              return (
                <div
                  key={step.n}
                  className="reveal group relative rounded-2xl border border-border bg-card p-6 transition-all duration-300 hover:-translate-y-1.5 hover:border-primary/40 hover:shadow-lg"
                  style={{ transitionDelay: `${i * 90}ms` }}
                >
                  <div className="flex items-center justify-between">
                    <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-primary/10 text-primary transition-colors group-hover:bg-primary group-hover:text-primary-foreground">
                      <Icon className="h-5 w-5" />
                    </span>
                    <span className="text-4xl font-extrabold text-border transition-colors group-hover:text-primary/30">
                      {step.n}
                    </span>
                  </div>
                  <h3 className="mt-4 font-semibold text-foreground">{step.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{step.body}</p>
                </div>
              )
            })}
          </div>
        </section>

        {/* ───────────────────────── illustrated features ───────────────────────── */}
        <section className="py-6">
          <div className="reveal mx-auto max-w-2xl text-center">
            <span className="text-xs font-bold tracking-[0.25em] text-primary uppercase">
              Features
            </span>
            <h2 className="mt-3 text-3xl font-bold tracking-tight text-foreground sm:text-4xl">
              Everything a research workflow needs
            </h2>
          </div>

          <div className="mt-12 grid gap-6 lg:grid-cols-3">
            {FEATURE_CARDS.map((f, i) => {
              const Art = f.art
              return (
                <div
                  key={f.title}
                  className="reveal group overflow-hidden rounded-2xl border border-border bg-card transition-all duration-300 hover:-translate-y-1.5 hover:shadow-xl"
                  style={{ transitionDelay: `${i * 110}ms` }}
                >
                  <div className="border-b border-border bg-background/60 p-4">
                    <Art className="w-full rounded-lg transition-transform duration-500 group-hover:scale-[1.03]" />
                  </div>
                  <div className="p-6">
                    <h3 className="text-lg font-semibold text-foreground">{f.title}</h3>
                    <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{f.body}</p>
                    <div className="mt-4 flex flex-wrap gap-2">
                      {f.tags.map((t) => (
                        <span
                          key={t}
                          className="rounded-full border border-primary/25 bg-primary/8 px-2.5 py-1 text-xs font-medium text-primary"
                        >
                          {t}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              )
            })}
          </div>

          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {MINI_FEATURES.map((f, i) => {
              const Icon = f.icon
              return (
                <div
                  key={f.title}
                  className="reveal rounded-xl border border-border bg-card/70 p-5 transition-colors hover:border-primary/40 hover:bg-card"
                  style={{ transitionDelay: `${(i % 4) * 70}ms` }}
                >
                  <Icon className="h-5 w-5 text-primary" />
                  <h4 className="mt-3 text-sm font-semibold text-foreground">{f.title}</h4>
                  <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{f.body}</p>
                </div>
              )
            })}
          </div>
        </section>

        {/* ───────────────────────── about ───────────────────────── */}
        <section className="py-20">
          <div className="grid items-center gap-10 lg:grid-cols-2">
            <div className="reveal">
              <span className="text-xs font-bold tracking-[0.25em] text-primary uppercase">
                About ContextForge
              </span>
              <h2 className="mt-3 text-3xl font-bold tracking-tight text-foreground sm:text-4xl">
                Built end-to-end, honest about every layer
              </h2>
              <p className="mt-4 leading-relaxed text-muted-foreground">
                ContextForge is a production-inspired research assistant: a React +
                TypeScript front end over a FastAPI backend with LangGraph-orchestrated
                workflows, hybrid retrieval (FAISS + BM25 fused with RRF and
                cross-encoder reranking), JWT auth with workspace roles, an MCP server
                for Claude Desktop, and CI that runs tests, migrations and image builds
                on every push.
              </p>
              <p className="mt-3 leading-relaxed text-muted-foreground">
                It runs out of the box without spending a cent: with no API key the
                app switches to a <strong className="text-foreground">clearly-labelled
                mock LLM mode</strong> — badges everywhere say so. Add an Anthropic key
                and the same pipeline answers with Claude.
              </p>
              <ul className="mt-5 space-y-2">
                {[
                  'No fabricated results — every metric on screen is a real recorded run',
                  'Every citation quote validated against its source chunk',
                  '50-case evaluation set with authored, documented labels',
                ].map((line) => (
                  <li key={line} className="flex items-start gap-2 text-sm text-muted-foreground">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" />
                    {line}
                  </li>
                ))}
              </ul>
            </div>

            <div className="reveal rounded-2xl border border-border bg-card p-7" style={{ transitionDelay: '120ms' }}>
              <h3 className="font-semibold text-foreground">The stack</h3>
              <div className="mt-4 flex flex-wrap gap-2">
                {STACK.map((s) => (
                  <span
                    key={s}
                    className="rounded-full border border-border bg-background px-3 py-1.5 text-xs font-medium text-muted-foreground transition-colors hover:border-primary/40 hover:text-primary"
                  >
                    {s}
                  </span>
                ))}
              </div>
              <div className="mt-6 rounded-xl bg-accent/50 p-4 text-sm text-accent-foreground">
                <strong>Demo account:</strong> sign up is instant, or ask for the
                seeded demo login to explore a workspace already filled with sample
                research papers.
              </div>
            </div>
          </div>
        </section>

        {/* ───────────────────────── final CTA ───────────────────────── */}
        <section className="pb-24">
          <div className="reveal relative overflow-hidden rounded-3xl border border-primary/25 bg-card px-8 py-14 text-center">
            <div
              className="pointer-events-none absolute inset-0"
              style={{
                background:
                  'radial-gradient(70% 90% at 50% 0%, rgba(240,138,36,0.14), transparent 70%)',
              }}
            />
            <div className="relative">
              <ForgeLogo className="mx-auto h-12 w-12" />
              <h2 className="mt-5 text-3xl font-bold tracking-tight text-foreground sm:text-4xl">
                Ready to forge your research?
              </h2>
              <p className="mx-auto mt-3 max-w-xl text-muted-foreground">
                Create a workspace, drop in your first documents and ask a question —
                the whole loop takes about a minute.
              </p>
              <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                {startButton('cf-pulse px-8')}
                {!user && (
                  <Button size="lg" variant="ghost" asChild>
                    <Link to="/login">I already have an account</Link>
                  </Button>
                )}
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* ───────────────────────── footer ───────────────────────── */}
      <footer className="border-t border-border py-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-6 sm:flex-row">
          <div className="flex items-center gap-2.5">
            <ForgeLogo className="h-7 w-7 text-xs" />
            <span className="text-sm font-semibold text-foreground">
              <span>Context</span>
              <span className="text-primary">Forge</span>
            </span>
          </div>
          <p className="text-xs text-muted-foreground">
            Retrieve. Reason. Verify. — © 2026 ContextForge
          </p>
          <div className="flex gap-4 text-xs">
            <Link to="/login" className="text-muted-foreground hover:text-primary">
              Sign in
            </Link>
            <Link to="/register" className="text-muted-foreground hover:text-primary">
              Sign up
            </Link>
          </div>
        </div>
      </footer>
    </div>
  )
}
