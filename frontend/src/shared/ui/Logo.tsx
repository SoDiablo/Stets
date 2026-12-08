import { useId } from 'react'

export interface StetsMarkProps {
  /** Rendered width and height in px. */
  size?: number
  /** Accessible name; omit when the word "STETS" is shown next to the mark. */
  title?: string
  className?: string
}

/**
 * The STETS mark: a hexagon (a bolt nut for maintenance, a panel of a ball) holding a
 * chamfered "S" in jersey lettering. Same drawing as public/favicon.svg — change both together.
 */
export function StetsMark({ size = 32, title, className }: StetsMarkProps) {
  const gradient = `stets-mark-${useId().replace(/:/g, '')}`
  return (
    <svg
      viewBox="0 0 48 48"
      width={size}
      height={size}
      className={className}
      role={title ? 'img' : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      focusable="false"
    >
      <defs>
        <linearGradient id={gradient} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#2a4b8c" />
          <stop offset="1" stopColor="#13254a" />
        </linearGradient>
      </defs>
      <path
        d="M24 2.5 42.6 13.25V34.75L24 45.5 5.4 34.75V13.25Z"
        fill={`url(#${gradient})`}
        stroke="#7fa3d6"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <path
        d="M31 15.5H20.5L17 19V21L20.5 24.5H27.5L31 28V30L27.5 33.5H17"
        fill="none"
        stroke="#fff"
        strokeWidth="3.8"
        strokeLinejoin="round"
      />
    </svg>
  )
}
