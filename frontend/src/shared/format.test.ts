import { describe, expect, it } from 'vitest'
import { formatDate, formatDateTime, formatNumber, initials } from './format'

describe('display formats (design reference §2.2)', () => {
  it('uses a dot as thousands separator', () => {
    expect(formatNumber(1250)).toBe('1.250')
  })

  it('shows dates as GG.AA.YYYY without a time-zone shift', () => {
    expect(formatDate('2026-12-08')).toBe('08.12.2026')
  })

  it('shows API timestamps in Istanbul time', () => {
    expect(formatDateTime('2026-12-08T21:15:00Z')).toBe('09.12.2026 00:15')
  })

  it('makes initials with Turkish capitals', () => {
    expect(initials('Ayşe Yılmaz')).toBe('AY')
    expect(initials('ilknur çelik')).toBe('İÇ')
  })
})
