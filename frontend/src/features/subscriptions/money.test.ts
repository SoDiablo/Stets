import { describe, expect, it } from 'vitest'
import { formatMoney } from '../../shared/format'
import { amountText, parseAmount, percentText, previewPrice, priceNote } from './money'

describe('money', () => {
  it.each([
    ['900', '900'],
    ['900,50', '900.50'],
    ['900.50', '900.50'],
    ['1.250,50', '1250.50'],
    ['1.000', '1000'],
    [' 1.000 TL ', '1000'],
    ['', null],
    ['-5', null],
    ['1,234', null],
    ['12.34.5', null],
  ])('reads %s as %s', (text, value) => expect(parseAmount(text)).toBe(value))

  it('writes amounts the Turkish way', () => {
    expect(formatMoney('1000.00')).toBe('1.000,00\u00a0TL')
    expect(formatMoney('-500.00')).toBe('−500,00\u00a0TL')
    expect(amountText('1000.00')).toBe('1000')
    expect(amountText('450.50')).toBe('450,50')
    expect(percentText('10.00')).toBe('%10')
    expect(percentText('12.50')).toBe('%12,5')
  })

  it('previews the price like the server: a discount, or a special price', () => {
    expect(previewPrice('1000.00', { discount: '', custom: '' })).toBe(1000)
    expect(previewPrice('1000.00', { discount: '10', custom: '' })).toBe(900)
    expect(previewPrice('99.99', { discount: '12,5', custom: '' })).toBe(87.49)
    expect(previewPrice('1000.00', { discount: '', custom: '450,50' })).toBe(450.5)
    expect(previewPrice('1000.00', { discount: '101', custom: '' })).toBeNull()
  })

  it('explains a price below the list price only', () => {
    const item = { list_price: '1000.00', discount_percent: '10.00', price: '900.00' }
    expect(priceNote(item)).toBe('1.000,00\u00a0TL yerine, %10 indirim')
    expect(priceNote({ ...item, discount_percent: null })).toBe('1.000,00\u00a0TL yerine')
    expect(priceNote({ ...item, price: '1000.00' })).toBeNull()
  })
})
