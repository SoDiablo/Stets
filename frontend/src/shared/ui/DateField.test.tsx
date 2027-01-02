import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { describe, expect, it, vi } from 'vitest'
import { complete, mask, read, toText } from './date-text'
import { DateInput, DateTimeInput, Field, TimeInput } from './Field'
import { Modal } from './Modal'

describe('date text', () => {
  it('shows GG.AA.YYYY and 24-hour SS:DD', () => {
    expect(toText('2027-01-05')).toBe('05.01.2027')
    expect(toText('2027-01-05T21:00')).toBe('05.01.2027 21:00')
    expect(toText('08:00:00')).toBe('08:00')
    expect(toText('')).toBe('')
  })

  it.each([
    ['05012027', 'date', '05.01.2027'],
    ['05', 'date', '05.'],
    ['5.1.2027', 'date', '05.01.2027'],
    ['5/1/2027', 'date', '05.01.2027'],
    ['ab', 'date', ''],
    ['2027-01-05', 'date', '05.01.2027'],
    ['050120272130', 'datetime', '05.01.2027 21:30'],
    ['05.01.2027 9:30', 'datetime', '05.01.2027 09:30'],
    ['2130', 'time', '21:30'],
    ['9:30', 'time', '09:30'],
    ['213099', 'time', '21:30'],
  ] as const)('masks %s as %s → %s', (typed, kind, shown) => {
    expect(mask(typed, kind)).toBe(shown)
  })

  it('lets Backspace pass a separator and completes short texts', () => {
    expect(mask('05', 'date', true)).toBe('05')
    expect(complete('9', 'time')).toBe('09:00')
    expect(complete('21:', 'time')).toBe('21:00')
    expect(complete('05.01.27', 'date')).toBe('05.01.2027')
  })

  it('has no value for a date that does not exist, and keeps one outside the limits', () => {
    expect(read('31.02.2027', 'date')).toEqual({
      value: '',
      problem: '31.02.2027 geçerli bir tarih değil.',
    })
    expect(read('29.02.2028', 'date')).toEqual({ value: '2028-02-29' })
    expect(read('05.13.2027', 'date').value).toBe('')
    expect(read('05.01.2027 24:00', 'datetime').value).toBe('')
    expect(read('25:00', 'time').value).toBe('')
    expect(read('20.01.2027', 'date', { max: '2027-01-16' })).toEqual({
      value: '2027-01-20',
      problem: 'En geç 16.01.2027 seçilebilir.',
    })
    expect(read('21:30', 'time', { step: 3600 }).problem).toBe('Tam saat girin (ör. 21:00).')
  })
})

interface Values {
  day: string
  at: string
  hour: string
}

function Form({ onSave, values }: { onSave: (values: Values) => void; values: Values }) {
  const { register, handleSubmit, reset, setValue } = useForm<Values>({ defaultValues: values })
  return (
    <form noValidate onSubmit={handleSubmit((saved) => onSave(saved))}>
      <Field label="Gün">
        <DateInput {...register('day')} />
      </Field>
      <Field label="Zaman">
        <DateTimeInput {...register('at')} />
      </Field>
      <Field label="Saat">
        <TimeInput step={3600} {...register('hour')} />
      </Field>
      <button type="submit">Kaydet</button>
      <button type="button" onClick={() => reset()}>
        Sıfırla
      </button>
      <button type="button" onClick={() => setValue('day', '2027-03-01')}>
        Ata
      </button>
    </form>
  )
}

const EMPTY = { day: '', at: '', hour: '' }
const save = () => userEvent.click(screen.getByRole('button', { name: 'Kaydet' }))

describe('date fields in a form', () => {
  it('shows the saved values and sends them back unchanged', async () => {
    const values = { day: '2027-01-05', at: '2027-01-05T21:15', hour: '20:00' }
    const onSave = vi.fn()
    render(<Form onSave={onSave} values={values} />)

    expect(screen.getByLabelText('Gün')).toHaveValue('05.01.2027')
    expect(screen.getByLabelText('Zaman')).toHaveValue('05.01.2027 21:15')
    expect(screen.getByLabelText('Saat')).toHaveValue('20:00')
    await save()
    expect(onSave).toHaveBeenCalledWith(values)
  })

  it('types digits only, follows setValue and reset, and sends the native values', async () => {
    const onSave = vi.fn()
    render(<Form onSave={onSave} values={EMPTY} />)
    await save()
    expect(onSave).toHaveBeenLastCalledWith(EMPTY)

    await userEvent.type(screen.getByLabelText('Gün'), '05012027')
    await userEvent.type(screen.getByLabelText('Zaman'), '050120272115')
    await userEvent.type(screen.getByLabelText('Saat'), '21')
    await save()
    expect(onSave).toHaveBeenLastCalledWith({
      day: '2027-01-05',
      at: '2027-01-05T21:15',
      hour: '21:00',
    })

    await userEvent.click(screen.getByRole('button', { name: 'Ata' }))
    expect(screen.getByLabelText('Gün')).toHaveValue('01.03.2027')
    await userEvent.click(screen.getByRole('button', { name: 'Sıfırla' }))
    expect(screen.getByLabelText('Gün')).toHaveValue('')
    await save()
    expect(onSave).toHaveBeenLastCalledWith(EMPTY)
  })

  it('an impossible date is explained and the form is not sent', async () => {
    const onSave = vi.fn()
    render(<Form onSave={onSave} values={EMPTY} />)
    const day = screen.getByLabelText('Gün')
    await userEvent.type(day, '31022027')
    await save()

    expect(screen.getByText('31.02.2027 geçerli bir tarih değil.')).toBeVisible()
    expect(day).toHaveValue('31.02.2027')
    expect(day).toHaveAttribute('aria-invalid', 'true')
    expect(day).toHaveAccessibleDescription('31.02.2027 geçerli bir tarih değil.')
    expect(onSave).not.toHaveBeenCalled()

    await userEvent.clear(day)
    await userEvent.type(day, '28022027')
    await save()
    expect(onSave).toHaveBeenCalledWith({ ...EMPTY, day: '2027-02-28' })
  })
})

function Filter({ onDay }: { onDay: (day: string) => void }) {
  const [day, setDay] = useState('2027-01-10')
  return (
    <DateInput
      aria-label="Gün"
      min="2027-01-04"
      max="2027-01-16"
      value={day}
      onChange={(event) => {
        setDay(event.target.value)
        onDay(event.target.value)
      }}
    />
  )
}

describe('calendar', () => {
  const openCalendar = async () => {
    await userEvent.click(screen.getByRole('button', { name: 'Takvimi aç' }))
    return screen.getByRole('dialog', { name: 'Tarih seçin' })
  }

  it('is Turkish, starts on Monday and allows only the days inside the limits', async () => {
    const onDay = vi.fn()
    render(<Filter onDay={onDay} />)
    const dialog = await openCalendar()

    expect(within(dialog).getByText('Ocak 2027')).toBeVisible()
    expect(within(dialog).getAllByRole('columnheader')[0]).toHaveAttribute('abbr', 'Pazartesi')
    expect(within(dialog).getByRole('button', { name: '10 Ocak 2027 Pazar' })).toHaveFocus()
    expect(within(dialog).getByRole('button', { name: '3 Ocak 2027 Pazar' })).toBeDisabled()
    expect(within(dialog).getByRole('button', { name: '17 Ocak 2027 Pazar' })).toBeDisabled()
    expect(within(dialog).getByRole('button', { name: 'Sonraki ay' })).toBeDisabled()

    await userEvent.click(within(dialog).getByRole('button', { name: '12 Ocak 2027 Salı' }))
    expect(onDay).toHaveBeenLastCalledWith('2027-01-12')
    expect(screen.getByLabelText('Gün')).toHaveValue('12.01.2027')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(screen.getByRole('button', { name: 'Takvimi aç' })).toHaveFocus()
  })

  it('works with the keyboard and stays inside the limits', async () => {
    const onDay = vi.fn()
    render(<Filter onDay={onDay} />)
    await openCalendar()
    await userEvent.keyboard('{ArrowDown}{ArrowLeft}{Enter}') // 17 is over the limit → 16 → 15
    expect(onDay).toHaveBeenLastCalledWith('2027-01-15')
  })

  it('Esc closes only the calendar, not the modal around the field', async () => {
    const onClose = vi.fn()
    render(
      <Modal open onClose={onClose} title="Form">
        <DateInput aria-label="Gün" />
      </Modal>,
    )
    fireEvent(await openCalendar(), new Event('cancel', { cancelable: true }))
    expect(screen.queryByRole('dialog', { name: 'Tarih seçin' })).toBeNull()
    expect(onClose).not.toHaveBeenCalled()
  })

  it('a typed day outside the limits is explained', async () => {
    render(<Filter onDay={vi.fn()} />)
    fireEvent.change(screen.getByLabelText('Gün'), { target: { value: '20.01.2027' } })
    expect(await screen.findByText('En geç 16.01.2027 seçilebilir.')).toBeVisible()
  })

  it('picks a day and a 24-hour time', async () => {
    const onSave = vi.fn()
    render(<Form onSave={onSave} values={{ ...EMPTY, at: '2027-01-05T21:15' }} />)
    await userEvent.click(screen.getAllByRole('button', { name: 'Takvimi aç' })[1])
    const dialog = screen.getByRole('dialog', { name: 'Tarih ve saat seçin' })
    await userEvent.click(within(dialog).getByRole('button', { name: '6 Ocak 2027 Çarşamba' }))
    await userEvent.selectOptions(within(dialog).getByLabelText('Saat'), '23')
    await userEvent.selectOptions(within(dialog).getByLabelText('Dakika'), '30')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Tamam' }))
    await waitFor(() => expect(screen.getByLabelText('Zaman')).toHaveValue('06.01.2027 23:30'))
    await save()
    expect(onSave).toHaveBeenCalledWith({ ...EMPTY, at: '2027-01-06T23:30' })
  })
})
