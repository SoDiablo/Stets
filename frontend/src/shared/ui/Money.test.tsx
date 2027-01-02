/** #181: short money amounts and the app's own tooltip. jsdom measures nothing, so the widths are
 * given here; the real layout is checked in the browser. */
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Money } from './Money'

const FULL = '339.233,23 TL'
let room = 0
let resize: () => void

beforeEach(() => {
  room = 200
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(callback: () => void) {
        resize = callback
      }
      observe() {}
      disconnect() {}
    },
  )
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (
    this: HTMLElement,
  ) {
    const text = this.dataset.full // the probe: 10 px for each character
    return new DOMRect(0, 100, text && !this.dataset.short ? text.length * 10 : room, 20)
  })
})
afterEach(() => vi.restoreAllMocks())

const resizeTo = (width: number) => {
  room = width
  act(() => resize())
}
const bubble = () => document.querySelector('[popover]')
const trigger = () => screen.getByText('339 Bin TL').parentElement!

describe('Money', () => {
  it('is short only while the box is too small', () => {
    const { container } = render(<Money value="339233.23" />)
    expect(screen.getByText(FULL)).toBeVisible()
    expect(container.querySelector('[tabindex]')).toBeNull() // nothing hidden, no tooltip

    resizeTo(100)
    expect(screen.getByText('339 Bin TL')).toBeVisible()
    expect(screen.getByText(FULL)).toHaveClass('visually-hidden') // for screen readers

    resizeTo(200)
    expect(screen.queryByText('339 Bin TL')).toBeNull()
    expect(screen.getByText(FULL)).not.toHaveClass('visually-hidden')
  })

  it('keeps an amount without a short form', () => {
    room = 10
    const { container } = render(<Money value="999" />)
    expect(screen.getByText('999,00 TL')).toBeVisible()
    expect(container.querySelector('[tabindex]')).toBeNull()
  })

  it('shows the full amount on hover, without a native title', async () => {
    room = 100
    const { container } = render(<Money value="339233.23" />)
    expect(bubble()).toBeNull()

    await userEvent.hover(trigger())
    expect(bubble()).toHaveTextContent(FULL)
    expect(container.querySelector('[title]')).toBeNull()

    await userEvent.unhover(trigger())
    expect(bubble()).toBeNull()
  })

  it('opens on keyboard focus; Esc closes only the tooltip', async () => {
    room = 100
    const outer = vi.fn()
    window.addEventListener('keydown', outer)
    render(<Money value="339233.23" />)

    await userEvent.tab()
    expect(trigger()).toHaveFocus()
    expect(bubble()).toHaveTextContent(FULL)
    outer.mockClear()
    await userEvent.keyboard('{Escape}')
    expect(bubble()).toBeNull()
    expect(outer).not.toHaveBeenCalled()
    window.removeEventListener('keydown', outer)

    await userEvent.tab()
    await userEvent.tab()
    expect(bubble()).not.toBeNull()
    await userEvent.tab()
    expect(bubble()).toBeNull()
  })

  it('opens on a tap, also inside a label, and closes on a tap elsewhere', async () => {
    room = 100
    render(
      <>
        <label>
          <input type="radio" />
          <Money value="339233.23" />
        </label>
        <p>dışarı</p>
      </>,
    )
    const user = userEvent.setup()
    await user.pointer({ keys: '[TouchA]', target: trigger() })
    expect(bubble()).toHaveTextContent(FULL)

    await user.pointer({ keys: '[TouchA]', target: screen.getByText('dışarı') })
    expect(bubble()).toBeNull()
  })
})
