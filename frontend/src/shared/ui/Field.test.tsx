import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import { Field, Input, Select, Stepper, Switch } from './Field'

describe('Field', () => {
  it('labels its control', () => {
    render(
      <Field label="Ürün adı">
        <Input />
      </Field>,
    )

    expect(screen.getByLabelText('Ürün adı')).toBeInstanceOf(HTMLInputElement)
  })

  it('marks the control invalid and describes it with the error and the hint', () => {
    render(
      <Field
        label="Minimum stok"
        hint="0 veya daha büyük"
        error="Minimum stok 0 veya pozitif tam sayı olmalıdır."
      >
        <Input />
      </Field>,
    )

    const input = screen.getByLabelText('Minimum stok')
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(input).toHaveAccessibleDescription(
      'Minimum stok 0 veya pozitif tam sayı olmalıdır. 0 veya daha büyük',
    )
  })

  it('is valid without an error', () => {
    render(
      <Field label="Kategori" hint="Kategori zorunludur.">
        <Select>
          <option>Toplar</option>
        </Select>
      </Field>,
    )

    const select = screen.getByLabelText('Kategori')
    expect(select).not.toHaveAttribute('aria-invalid')
    expect(select).toHaveAccessibleDescription('Kategori zorunludur.')
  })
})

function StepperHarness() {
  const [value, setValue] = useState(1)
  return (
    <Field label="Miktar">
      <Stepper value={value} onChange={setValue} min={1} max={3} />
    </Field>
  )
}

describe('Stepper', () => {
  it('counts within min and max', async () => {
    render(<StepperHarness />)
    const input = screen.getByLabelText('Miktar')
    const plus = screen.getByRole('button', { name: 'Artır' })

    expect(screen.getByRole('button', { name: 'Azalt' })).toBeDisabled()
    await userEvent.click(plus)
    await userEvent.click(plus)
    expect(input).toHaveValue('3')
    expect(plus).toBeDisabled()
  })
})

function SwitchHarness() {
  const [on, setOn] = useState(true)
  return <Switch checked={on} onChange={setOn} label="Hesap durumu" />
}

describe('Switch', () => {
  it('toggles with the keyboard', async () => {
    render(<SwitchHarness />)
    const toggle = screen.getByRole('switch', { name: 'Hesap durumu' })

    toggle.focus()
    await userEvent.keyboard(' ')

    expect(toggle).toHaveAttribute('aria-checked', 'false')
  })
})
