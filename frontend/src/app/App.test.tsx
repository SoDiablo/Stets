import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { App } from './App'

describe('App', () => {
  it('renders the product name in Turkish', () => {
    render(<App />)

    expect(screen.getByRole('heading', { name: 'STETS' })).toBeInTheDocument()
    expect(screen.getByText('Spor Tesisi ve Ekipman Takip Sistemi')).toBeInTheDocument()
  })
})
