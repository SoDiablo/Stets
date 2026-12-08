/**
 * Icons drawn in the design reference (design-reference.html), reproduced exactly so the shell
 * matches it. For any icon the reference does not draw, use lucide-react (approved, T-STYLE)
 * with the same size and stroke.
 *
 * All icons are decorative (aria-hidden); the control around them carries the Turkish label.
 */
import type { ReactNode, SVGProps } from 'react'

type IconProps = Omit<SVGProps<SVGSVGElement>, 'children'> & { size?: number }

function icon(paths: ReactNode, defaultStroke = 2) {
  function Icon({ size = 18, strokeWidth = defaultStroke, ...rest }: IconProps) {
    return (
      <svg
        viewBox="0 0 24 24"
        width={size}
        height={size}
        fill="none"
        stroke="currentColor"
        strokeWidth={strokeWidth}
        aria-hidden="true"
        focusable="false"
        {...rest}
      >
        {paths}
      </svg>
    )
  }
  return Icon
}

/** Brand: running figure. */
export const RunnerIcon = icon(
  <>
    <circle cx="14" cy="4" r="2" />
    <path d="M6 21l3-6 3 2v4M9 15l2-6 4 3 3-1M11 9l-4 1-2 3" />
  </>,
)

// Sidebar (stroke 1.8 in the reference)
export const HomeIcon = icon(
  <path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" />,
  1.8,
)
export const BoxIcon = icon(
  <>
    <path d="M21 8l-9-5-9 5v8l9 5 9-5z" />
    <path d="M3 8l9 5 9-5" />
  </>,
  1.8,
)
export const ClipboardIcon = icon(<path d="M9 4h6v3H9zM6 6h12v15H6z" />, 1.8)
export const FieldIcon = icon(
  <>
    <rect x="3" y="5" width="18" height="14" rx="1" />
    <path d="M12 5v14" />
    <circle cx="12" cy="12" r="2.5" />
  </>,
  1.8,
)
export const CalendarIcon = icon(
  <>
    <rect x="3" y="5" width="18" height="16" rx="2" />
    <path d="M3 10h18M8 3v4M16 3v4" />
  </>,
  1.8,
)
export const WrenchIcon = icon(<path d="M14 7l3-3 3 3-3 3M17 4l-9 9-4 1 1-4 9-9" />, 1.8)
export const ChartIcon = icon(<path d="M5 20V10M12 20V4M19 20v-7" />, 1.8)
export const UsersIcon = icon(
  <>
    <circle cx="9" cy="8" r="3" />
    <path d="M3 20c0-3 3-5 6-5s6 2 6 5M17 11a3 3 0 1 0 0-6M21 20c0-2-1-4-3-4.5" />
  </>,
  1.8,
)
export const SettingsIcon = icon(
  <>
    <circle cx="12" cy="12" r="3" />
    <path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2" />
  </>,
  1.8,
)

// Header and controls
export const MenuIcon = icon(<path d="M4 6h16M4 12h16M4 18h16" />)
export const SearchIcon = icon(
  <>
    <circle cx="11" cy="11" r="7" />
    <path d="M20 20l-3.5-3.5" />
  </>,
)
export const BellIcon = icon(
  <path d="M6 8a6 6 0 0 1 12 0c0 7 3 8 3 8H3s3-1 3-8M10 20a2 2 0 0 0 4 0" />,
  1.8,
)
export const LogoutIcon = icon(<path d="M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10" />)
export const PlusIcon = icon(<path d="M12 5v14M5 12h14" />)
export const EditIcon = icon(<path d="M4 20h4L19 9l-4-4L4 16z" />)
export const EyeIcon = icon(
  <>
    <path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z" />
    <circle cx="12" cy="12" r="3" />
  </>,
)

// Dashboard indicator tiles (stroke 2 in the reference)
export const PackageIcon = icon(
  <>
    <path d="M21 8l-9-5-9 5v8l9 5 9-5z" />
    <path d="M3 8l9 5 9-5M12 13v8" />
  </>,
)
export const WarningIcon = icon(
  <>
    <path d="M12 3l10 18H2z" />
    <path d="M12 10v4M12 17v.5" />
  </>,
)
export const UserCheckIcon = icon(
  <>
    <circle cx="9" cy="8" r="3" />
    <path d="M3 20c0-3 3-5 6-5s6 2 6 5M16 11l2 2 4-4" />
  </>,
)

// States (stroke 1.5 in the reference)
export const EmptyBoxIcon = icon(<path d="M21 8l-9-5-9 5v8l9 5 9-5z" />, 1.5)
export const ErrorIcon = icon(
  <>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7v6M12 16v.5" />
  </>,
  1.5,
)
export const LockIcon = icon(
  <>
    <rect x="5" y="11" width="14" height="10" rx="2" />
    <path d="M8 11V8a4 4 0 0 1 8 0v3" />
  </>,
  1.5,
)
export const ClockIcon = icon(
  <>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7v5l3 2" />
  </>,
  1.5,
)
