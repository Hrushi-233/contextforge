import { useEffect, useRef, useState } from 'react'
import { ForgeLogo } from '@/components/Art'

/**
 * Opening splash: types the ContextForge wordmark in the centre of the
 * screen, then slides/scales it onto the sidebar brand (top-left corner)
 * where the project name stays, and fades the overlay away.
 *
 * Plays once per full page load (App remounts only on reload, not on
 * client-side navigation).
 */

const WORD = 'ContextForge'
const SPLIT = 7 // "Context" | "Forge" — Forge gets the red-orange accent
const CHAR_MS = 65
const HOLD_MS = 550 // pause after typing (tagline fades in)
const SLIDE_MS = 700
const FADE_MS = 350

type Phase = 'typing' | 'hold' | 'slide' | 'fade'
type Target = { x: number; y: number; scale: number }

export function SplashIntro({ onDone }: { onDone: () => void }) {
  const titleRef = useRef<HTMLDivElement>(null)
  const [typed, setTyped] = useState(0)
  const [phase, setPhase] = useState<Phase>('typing')
  const [target, setTarget] = useState<Target | null>(null)

  // typing → hold → slide
  useEffect(() => {
    const timers: number[] = []
    let i = 0
    const iv = window.setInterval(() => {
      i += 1
      setTyped(i)
      if (i >= WORD.length) {
        window.clearInterval(iv)
        timers.push(window.setTimeout(() => setPhase('hold'), 0))
        timers.push(
          window.setTimeout(() => setPhase('slide'), HOLD_MS),
        )
      }
    }, CHAR_MS)
    return () => {
      window.clearInterval(iv)
      timers.forEach((t) => window.clearTimeout(t))
    }
  }, [])

  // measure the sidebar brand and fly the wordmark onto it
  useEffect(() => {
    if (phase !== 'slide') return
    const el = titleRef.current
    if (!el) return
    const r = el.getBoundingClientRect()
    const brand = document.getElementById('brand-title')
    const b = brand?.getBoundingClientRect()
    let next: Target
    if (b && b.width > 0) {
      next = {
        x: b.left + b.width / 2 - (r.left + r.width / 2),
        y: b.top + b.height / 2 - (r.top + r.height / 2),
        scale: Math.max(0.08, b.width / r.width),
      }
    } else {
      // no sidebar on this route (login/register) — land in the top-left corner
      next = {
        x: 130 - (r.left + r.width / 2),
        y: 30 - (r.top + r.height / 2),
        scale: 0.4,
      }
    }
    setTarget(next)
    const t = window.setTimeout(() => setPhase('fade'), SLIDE_MS)
    return () => window.clearTimeout(t)
  }, [phase])

  // fade out → hand over to the app
  useEffect(() => {
    if (phase !== 'fade') return
    const t = window.setTimeout(onDone, FADE_MS)
    return () => window.clearTimeout(t)
  }, [phase, onDone])

  const typedSoFar = WORD.slice(0, typed)
  const head = typedSoFar.slice(0, SPLIT)
  const tail = typedSoFar.slice(SPLIT)
  const showCaret = phase === 'typing' || phase === 'hold'

  return (
    <div
      className="pointer-events-none fixed inset-0 z-[100] flex items-center justify-center bg-background"
      style={{
        opacity: phase === 'fade' ? 0 : 1,
        transition: `opacity ${FADE_MS}ms ease-out`,
      }}
      aria-hidden="true"
    >
      {/* soft warm glow behind the wordmark */}
      <div
        className="absolute inset-0"
        style={{
          background:
            'radial-gradient(60% 50% at 50% 45%, rgba(226, 87, 30, 0.10), transparent 70%)',
        }}
      />

      <div className="relative flex flex-col items-center">
        <div
          ref={titleRef}
          className="flex select-none items-center gap-4 text-5xl font-bold tracking-tight will-change-transform"
          style={{
            transform: target
              ? `translate(${target.x}px, ${target.y}px) scale(${target.scale})`
              : 'none',
            transition: target
              ? `transform ${SLIDE_MS}ms cubic-bezier(0.65, 0, 0.35, 1)`
              : 'none',
          }}
        >
          <ForgeLogo className="h-[1.3em] w-[1.3em] text-[0.5em] shadow-md" />
          <span className="text-foreground">{head}</span>
          <span className="text-primary">{tail}</span>
          <span
            className="ml-1 inline-block w-[3px] bg-primary align-baseline"
            style={{
              height: '0.85em',
              opacity: showCaret ? 1 : 0,
              transition: 'opacity 150ms',
              animation: 'cf-blink 600ms step-end infinite',
            }}
          />
        </div>

        <div
          className="mt-3 text-sm tracking-[0.3em] text-muted-foreground uppercase"
          style={{
            opacity:
              phase === 'hold' ? 1 : phase === 'typing' ? 0 : 0,
            transition: 'opacity 300ms ease-out',
          }}
        >
          Retrieve. Reason. Verify.
        </div>
      </div>

      <style>{`
        @keyframes cf-blink {
          0%, 100% { opacity: 1; }
          50% { opacity: 0; }
        }
      `}</style>
    </div>
  )
}
