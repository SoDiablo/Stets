/**
 * Top-down site plan of a 105 × 68 m pitch (4.6 px per metre) with dimension lines — the
 * decorative drawing of the login panel. Purely decorative: hidden from assistive technology.
 */
export function PitchPlan({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 560 400" aria-hidden="true" focusable="false">
      <rect data-part="turf" x="38" y="40" width="483" height="313" />
      <g data-part="lines">
        <rect x="38" y="40" width="483" height="313" />
        <line x1="279.5" y1="40" x2="279.5" y2="353" />
        <circle cx="279.5" cy="196.5" r="42" />
        <circle data-part="spot" cx="279.5" cy="196.5" r="2.5" />
        <rect x="38" y="103" width="76" height="187" />
        <rect x="38" y="145" width="25" height="103" />
        <path d="M114 162a42 42 0 0 1 0 69" />
        <rect x="445" y="103" width="76" height="187" />
        <rect x="496" y="145" width="25" height="103" />
        <path d="M445 162a42 42 0 0 0 0 69" />
      </g>
      <g data-part="dimensions">
        <path d="M38 18v12M521 18v12M38 24h483" />
        <path d="M14 40h12M14 353h12M20 40v313" />
      </g>
      <rect data-part="label-bg" x="252" y="16" width="56" height="16" />
      <text x="280" y="28" textAnchor="middle">
        105 m
      </text>
      <rect data-part="label-bg" x="11" y="172" width="18" height="50" />
      <text x="0" y="0" textAnchor="middle" transform="translate(24 197) rotate(-90)">
        68 m
      </text>
    </svg>
  )
}
