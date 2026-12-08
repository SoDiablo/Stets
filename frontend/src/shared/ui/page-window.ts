/** Page numbers to show: always first and last, the current page and its neighbours. */
export function pageWindow(page: number, pages: number): (number | 'gap')[] {
  const wanted = new Set([1, pages, page - 1, page, page + 1].filter((n) => n >= 1 && n <= pages))
  const out: (number | 'gap')[] = []
  for (const n of [...wanted].sort((a, b) => a - b)) {
    const previous = out[out.length - 1]
    if (typeof previous === 'number' && n - previous > 1) out.push('gap')
    out.push(n)
  }
  return out
}
