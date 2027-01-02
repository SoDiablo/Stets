/** A money amount (#181): the full text while its box has room, otherwise the short form
 * ("339 Bin TL") with the full amount in a tooltip. For amounts that stand alone; inside a
 * sentence, which can wrap, use `formatMoney`. */
import { useLayoutEffect, useRef, useState } from 'react'
import { formatMoney, formatMoneyShort } from '../format'
import styles from './Money.module.css'
import { Tooltip } from './Tooltip'

/** In a table a smaller amount always keeps its column wide enough for the full text. */
const KEEP_IN_TABLE = 100_000

export function Money({ value }: { value: string | number }) {
  const full = formatMoney(value)
  const short = formatMoneyShort(value)
  const box = useRef<HTMLSpanElement>(null)
  const probe = useRef<HTMLSpanElement>(null)
  const [fits, setFits] = useState(true)

  useLayoutEffect(() => {
    const measure = () => {
      if (!box.current || !probe.current) return
      const room = box.current.getBoundingClientRect().width
      setFits(probe.current.getBoundingClientRect().width <= room + 0.5)
    }
    measure()
    // The probe changes its size with the amount and when the web font arrives.
    const observer = new ResizeObserver(measure)
    observer.observe(box.current!)
    observer.observe(probe.current!)
    return () => observer.disconnect()
  }, [])

  return (
    <span ref={box} className={styles.box}>
      {/* The size of the box never depends on the text shown, so nothing jumps or flickers. The
          texts are CSS content: they are not part of the page's text. */}
      <span
        className={styles.sizer}
        aria-hidden="true"
        data-full={full}
        data-short={short}
        data-cell={Math.abs(Number(value)) < KEEP_IN_TABLE ? full : short}
      />
      <span className={styles.probe} aria-hidden="true">
        <span ref={probe} data-full={full} />
      </span>
      <span className={styles.text}>
        {fits || short === full ? (
          full
        ) : (
          <Tooltip text={full}>
            <span aria-hidden="true">{short}</span>
            <span className="visually-hidden">{full}</span>
          </Tooltip>
        )}
      </span>
    </span>
  )
}
