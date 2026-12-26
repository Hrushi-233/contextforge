import type { SVGProps } from 'react'

/**
 * Hand-crafted SVG artwork for the landing page — all in the
 * ContextForge palette (cream / red-orange / warm black). No external
 * assets, so it stays crisp at any size and ships with the bundle.
 */

const INK = '#1c1310'
const RED = '#d6452c'
const ORANGE = '#f08a24'
const PEACH = '#fbe3cc'
const TAN = '#e9d7bc'
const CARD = '#fffbf2'
const CREAM = '#fdf6e9'

/** The CF brand mark — matches the sidebar badge. */
export function ForgeLogo({ className = 'h-9 w-9' }: { className?: string }) {
  return (
    <span
      className={`${className} flex shrink-0 items-center justify-center rounded-xl bg-primary font-bold text-primary-foreground shadow-sm`}
      style={{ letterSpacing: '-0.02em' }}
      aria-hidden="true"
    >
      CF
    </span>
  )
}

export function HeroArt(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 560 420" fill="none" role="img" aria-label="Documents being forged into a verified, cited answer" {...props}>
      <circle cx="280" cy="205" r="175" fill={PEACH} opacity="0.7" />
      <ellipse cx="280" cy="205" rx="235" ry="150" stroke={TAN} strokeWidth="2" strokeDasharray="6 10" />
      <circle cx="60" cy="150" r="7" fill={RED} />
      <circle cx="500" cy="140" r="7" fill={ORANGE} />
      <circle cx="470" cy="330" r="6" fill={RED} />
      <circle cx="95" cy="335" r="6" fill={ORANGE} />

      {/* incoming documents */}
      <g transform="rotate(-8 120 175)">
        <rect x="60" y="120" width="120" height="150" rx="10" fill={CARD} stroke={INK} strokeWidth="3" />
        <rect x="78" y="145" width="84" height="8" rx="4" fill={TAN} />
        <rect x="78" y="163" width="70" height="8" rx="4" fill={TAN} />
        <rect x="78" y="181" width="84" height="8" rx="4" fill={TAN} />
        <rect x="78" y="199" width="52" height="8" rx="4" fill={ORANGE} />
        <rect x="78" y="225" width="84" height="8" rx="4" fill={TAN} />
        <rect x="78" y="243" width="60" height="8" rx="4" fill={TAN} />
      </g>
      <g transform="rotate(6 175 300)">
        <rect x="120" y="245" width="110" height="130" rx="10" fill={CARD} stroke={INK} strokeWidth="3" />
        <rect x="138" y="270" width="74" height="8" rx="4" fill={TAN} />
        <rect x="138" y="288" width="60" height="8" rx="4" fill={TAN} />
        <rect x="138" y="306" width="74" height="8" rx="4" fill={RED} opacity="0.65" />
        <rect x="138" y="332" width="50" height="8" rx="4" fill={TAN} />
      </g>

      {/* the forge: anvil + sparks */}
      <g>
        <path d="M228 148 C 262 132, 322 132, 356 148 L 356 168 L 228 168 Z" fill={RED} />
        <path d="M228 156 L 196 168 L 228 180 Z" fill={RED} />
        <path d="M262 168 L 322 168 L 308 210 L 276 210 Z" fill={INK} />
        <path d="M244 210 L 340 210 L 352 236 L 232 236 Z" fill={INK} />
        <rect x="222" y="236" width="140" height="14" rx="7" fill={INK} />
        {/* sparks */}
        <path d="M292 96 l7 18 18 7 -18 7 -7 18 -7 -18 -18 -7 18 -7 Z" fill={ORANGE} />
        <path d="M240 118 l5 12 12 5 -12 5 -5 12 -5 -12 -12 -5 12 -5 Z" fill={RED} />
        <path d="M346 112 l5 12 12 5 -12 5 -5 12 -5 -12 -12 -5 12 -5 Z" fill={ORANGE} />
        <circle cx="322" cy="86" r="5" fill={RED} />
        <circle cx="258" cy="82" r="4" fill={ORANGE} />
      </g>

      {/* the forged answer */}
      <g transform="rotate(5 435 205)">
        <rect x="368" y="118" width="164" height="180" rx="14" fill={CARD} stroke={INK} strokeWidth="3" />
        <path d="M392 150 c0 -14 10 -24 24 -24 v16 c-5 0 -9 4 -9 9 h13 v22 h-28 Z M436 150 c0 -14 10 -24 24 -24 v16 c-5 0 -9 4 -9 9 h13 v22 h-28 Z" fill={RED} />
        <rect x="392" y="192" width="118" height="9" rx="4.5" fill={TAN} />
        <rect x="392" y="210" width="96" height="9" rx="4.5" fill={TAN} />
        <rect x="392" y="228" width="118" height="9" rx="4.5" fill={PEACH} />
        <rect x="392" y="254" width="72" height="24" rx="12" fill={PEACH} stroke={RED} strokeWidth="2" />
        <circle cx="508" cy="278" r="24" fill={ORANGE} stroke={INK} strokeWidth="3" />
        <path d="M497 278 l7 8 15 -17" stroke={CARD} strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
      </g>

      {/* magnifier */}
      <g>
        <circle cx="150" cy="98" r="34" stroke={RED} strokeWidth="6" fill={CREAM} fillOpacity="0.85" />
        <path d="M175 123 L 202 150" stroke={INK} strokeWidth="9" strokeLinecap="round" />
        <path d="M138 98 a12 12 0 0 0 12 12" stroke={ORANGE} strokeWidth="5" strokeLinecap="round" />
      </g>
    </svg>
  )
}

export function RetrievalArt(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 320 210" fill="none" role="img" aria-label="Two retrieval streams fusing into ranked passages" {...props}>
      <rect width="320" height="210" rx="16" fill={CREAM} />
      {/* stream A: vector curve */}
      <path d="M20 55 C 90 55, 110 100, 175 100" stroke={RED} strokeWidth="6" strokeLinecap="round" />
      <circle cx="20" cy="55" r="9" fill={RED} />
      {/* stream B: keyword blocks */}
      <g fill={INK}>
        <rect x="14" y="140" width="26" height="18" rx="5" />
        <rect x="48" y="134" width="26" height="18" rx="5" />
        <rect x="82" y="140" width="26" height="18" rx="5" />
        <rect x="116" y="134" width="26" height="18" rx="5" />
      </g>
      <path d="M150 143 L 175 110" stroke={INK} strokeWidth="6" strokeLinecap="round" strokeDasharray="2 12" />
      {/* fusion star */}
      <path d="M186 100 l9 -24 9 24 24 9 -24 9 -9 24 -9 -24 -24 -9 Z" fill={ORANGE} stroke={INK} strokeWidth="3" strokeLinejoin="round" />
      {/* ranked results */}
      <g>
        <rect x="216" y="34" width="86" height="44" rx="9" fill={CARD} stroke={RED} strokeWidth="3" />
        <rect x="228" y="47" width="50" height="7" rx="3.5" fill={RED} opacity="0.7" />
        <rect x="228" y="60" width="36" height="7" rx="3.5" fill={TAN} />
        <rect x="216" y="86" width="86" height="44" rx="9" fill={CARD} stroke={TAN} strokeWidth="3" />
        <rect x="228" y="99" width="56" height="7" rx="3.5" fill={TAN} />
        <rect x="228" y="112" width="40" height="7" rx="3.5" fill={TAN} />
        <rect x="216" y="138" width="86" height="44" rx="9" fill={CARD} stroke={TAN} strokeWidth="3" />
        <rect x="228" y="151" width="46" height="7" rx="3.5" fill={TAN} />
        <rect x="228" y="164" width="58" height="7" rx="3.5" fill={TAN} />
      </g>
      <circle cx="196" cy="52" r="20" stroke={RED} strokeWidth="5" fill={CARD} />
      <path d="M211 67 L 226 82" stroke={INK} strokeWidth="7" strokeLinecap="round" />
    </svg>
  )
}

export function CitationsArt(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 320 210" fill="none" role="img" aria-label="An answer bubble with validated source chips" {...props}>
      <rect width="320" height="210" rx="16" fill={CREAM} />
      <path d="M40 38 h190 a16 16 0 0 1 16 16 v78 a16 16 0 0 1 -16 16 h-130 l-30 30 v-30 h-30 a16 16 0 0 1 -16 -16 v-78 a16 16 0 0 1 16 -16 Z" fill={CARD} stroke={INK} strokeWidth="3" />
      <path d="M64 68 c0 -12 8 -20 20 -20 v13 c-4 0 -7 3 -7 7 h11 v19 h-24 Z M104 68 c0 -12 8 -20 20 -20 v13 c-4 0 -7 3 -7 7 h11 v19 h-24 Z" fill={RED} />
      <rect x="64" y="100" width="150" height="8" rx="4" fill={TAN} />
      <rect x="64" y="116" width="120" height="8" rx="4" fill={PEACH} />
      {/* source chips */}
      <g>
        <rect x="40" y="170" width="76" height="26" rx="13" fill={CARD} stroke={TAN} strokeWidth="2" />
        <circle cx="56" cy="183" r="6" fill={RED} />
        <rect x="68" y="179" width="34" height="7" rx="3.5" fill={TAN} />
        <rect x="126" y="170" width="76" height="26" rx="13" fill={CARD} stroke={TAN} strokeWidth="2" />
        <circle cx="142" cy="183" r="6" fill={ORANGE} />
        <rect x="154" y="179" width="34" height="7" rx="3.5" fill={TAN} />
        <rect x="212" y="170" width="76" height="26" rx="13" fill={CARD} stroke={TAN} strokeWidth="2" />
        <circle cx="228" cy="183" r="6" fill={INK} />
        <rect x="240" y="179" width="34" height="7" rx="3.5" fill={TAN} />
      </g>
      {/* validation shield */}
      <path d="M256 44 l30 11 v22 c0 20 -13 34 -30 41 -17 -7 -30 -21 -30 -41 v-22 Z" fill={ORANGE} stroke={INK} strokeWidth="3" strokeLinejoin="round" />
      <path d="M243 76 l9 10 18 -20" stroke={CARD} strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function EvaluationArt(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 320 210" fill="none" role="img" aria-label="Evaluation dashboard with score gauge and metrics" {...props}>
      <rect width="320" height="210" rx="16" fill={CREAM} />
      <rect x="24" y="26" width="190" height="158" rx="12" fill={CARD} stroke={INK} strokeWidth="3" />
      {/* bars */}
      <rect x="44" y="118" width="26" height="46" rx="6" fill={RED} />
      <rect x="80" y="94" width="26" height="70" rx="6" fill={ORANGE} />
      <rect x="116" y="72" width="26" height="92" rx="6" fill={RED} opacity="0.75" />
      <rect x="152" y="106" width="26" height="58" rx="6" fill={ORANGE} opacity="0.8" />
      <rect x="44" y="170" width="150" height="4" rx="2" fill={INK} opacity="0.7" />
      {/* gauge */}
      <path d="M60 78 a42 42 0 0 1 84 0" stroke={TAN} strokeWidth="12" strokeLinecap="round" fill="none" />
      <path d="M60 78 a42 42 0 0 1 62 -34" stroke={ORANGE} strokeWidth="12" strokeLinecap="round" fill="none" />
      <circle cx="102" cy="78" r="7" fill={INK} />
      <path d="M102 78 L 130 56" stroke={INK} strokeWidth="5" strokeLinecap="round" />
      {/* flask */}
      <path d="M252 46 h30 v34 l24 52 a16 16 0 0 1 -14 24 h-50 a16 16 0 0 1 -14 -24 l24 -52 Z" fill={CARD} stroke={INK} strokeWidth="3" strokeLinejoin="round" />
      <path d="M240 118 h54 l10 22 a12 12 0 0 1 -11 18 h-52 a12 12 0 0 1 -11 -18 Z" fill={RED} />
      <path d="M247 133 h40" stroke={CARD} strokeWidth="4" strokeLinecap="round" opacity="0.7" />
      <rect x="248" y="38" width="38" height="10" rx="5" fill={ORANGE} />
      <circle cx="262" cy="146" r="5" fill={CARD} opacity="0.8" />
      <circle cx="282" cy="152" r="4" fill={CARD} opacity="0.6" />
    </svg>
  )
}
