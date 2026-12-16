/**
 * NumberField tests (UI-6 / F1): typing, no leading zero, the stepper and clamping.
 */
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import { NumberField } from './NumberField'

function Harness({
  max,
  min = 1,
  initial = '1',
  clampOnBlur,
}: {
  max?: number
  min?: number
  initial?: string
  clampOnBlur?: boolean
}) {
  const [value, setValue] = useState(initial)
  return (
    <NumberField
      label="Miktar"
      value={value}
      onChange={setValue}
      min={min}
      max={max}
      clampOnBlur={clampOnBlur}
    />
  )
}

describe('NumberField', () => {
  it('keeps the typed text and allows an empty field', async () => {
    const user = userEvent.setup()
    render(<Harness />)

    const input = screen.getByLabelText('Miktar')
    await user.clear(input)
    expect(input).toHaveValue('')

    await user.type(input, '12')
    expect(input).toHaveValue('12')
  })

  it('never adds a leading zero', async () => {
    const user = userEvent.setup()
    render(<Harness initial="" />)

    const input = screen.getByLabelText('Miktar')
    await user.type(input, '007')
    expect(input).toHaveValue('7')
  })

  it('keeps a single typed zero as "0" and drops the letters', async () => {
    const user = userEvent.setup()
    render(<Harness initial="" />)

    const input = screen.getByLabelText('Miktar')
    await user.type(input, '0')
    expect(input).toHaveValue('0')

    // A letter stays in the field: the form validation shows its own message.
    await user.type(input, 'abc')
    expect(input).toHaveValue('0abc')
  })

  it('leaves a value below the minimum for the form validation', async () => {
    const user = userEvent.setup()
    render(<Harness min={1} clampOnBlur={false} />)

    const input = screen.getByLabelText('Miktar')
    await user.clear(input)
    await user.type(input, '0')
    await user.tab()
    // "0" is not clamped to 1: the form validation reports it.
    expect(input).toHaveValue('0')
  })

  it('leaves a value above the maximum for the form validation', async () => {
    const user = userEvent.setup()
    render(<Harness max={5} clampOnBlur={false} />)

    const input = screen.getByLabelText('Miktar')
    await user.clear(input)
    await user.type(input, '9')
    await user.tab()
    expect(input).toHaveValue('9')
  })

  it('steps up and down with the buttons and clamps at the bounds', async () => {
    const user = userEvent.setup()
    render(<Harness max={3} />)

    const input = screen.getByLabelText('Miktar')
    expect(input).toHaveValue('1')

    await user.click(screen.getByRole('button', { name: 'Artır' }))
    expect(input).toHaveValue('2')

    await user.click(screen.getByRole('button', { name: 'Artır' }))
    expect(input).toHaveValue('3')

    // Already at the maximum: the button is disabled.
    expect(screen.getByRole('button', { name: 'Artır' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Azalt' }))
    expect(input).toHaveValue('2')

    await user.click(screen.getByRole('button', { name: 'Azalt' }))
    expect(input).toHaveValue('1')
    expect(screen.getByRole('button', { name: 'Azalt' })).toBeDisabled()
  })

  it('clamps a too large value on blur', async () => {
    const user = userEvent.setup()
    render(<Harness max={5} />)

    const input = screen.getByLabelText('Miktar')
    await user.clear(input)
    await user.type(input, '99')
    expect(input).toHaveValue('99')

    await user.tab()
    expect(input).toHaveValue('5')
  })

  it('falls back to the minimum when the field is left empty', async () => {
    const user = userEvent.setup()
    render(<Harness />)

    const input = screen.getByLabelText('Miktar')
    await user.clear(input)
    await user.tab()
    expect(input).toHaveValue('1')
  })

  it('shows the upper bound as a hint', () => {
    render(<Harness max={7} />)

    expect(screen.getByText('En fazla: 7')).toBeInTheDocument()
  })

  it('offers a 1..N select when the maximum is small', async () => {
    const user = userEvent.setup()
    render(<Harness max={4} />)

    const select = screen.getByLabelText('Miktar - hızlı seçim')
    expect(select).toBeInTheDocument()
    expect(screen.getByRole('option', { name: '4' })).toBeInTheDocument()

    await user.selectOptions(select, '3')
    expect(screen.getByLabelText('Miktar')).toHaveValue('3')
  })

  it('does not offer the quick select when the maximum is large', () => {
    render(<Harness max={40} />)

    expect(screen.queryByLabelText('Miktar - hızlı seçim')).not.toBeInTheDocument()
  })
})
