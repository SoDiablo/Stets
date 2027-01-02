import { describe, expect, it } from 'vitest'
import {
  formatDate,
  formatDateTime,
  formatMoneyShort,
  formatNumber,
  formatPhone,
  initials,
} from './format'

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

  it.each([
    ['999', '999,00 TL'],
    ['1000', '1 Bin TL'],
    ['12345.67', '12,3 Bin TL'],
    ['339233.23', '339 Bin TL'],
    ['999999.99', '999 Bin TL'],
    ['1250000', '1,2 Milyon TL'],
    ['3400000000', '3,4 Milyar TL'],
    ['-339233.23', '−339 Bin TL'],
  ])('shortens %s to %s', (value, text) => {
    expect(formatMoneyShort(value).replaceAll('\u00a0', ' ')).toBe(text)
  })

  it('keeps a phone number on one line', () => {
    expect(formatPhone('0532 000 00 23')).toBe('0532\u00a0000\u00a000\u00a023')
  })

  it('makes initials with Turkish capitals', () => {
    expect(initials('Ayşe Yılmaz')).toBe('AY')
    expect(initials('ilknur çelik')).toBe('İÇ')
  })
})
