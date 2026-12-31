/** The server's QR drawing. As an <img>, so the SVG can never run or inject anything. */
import styles from './Access.module.css'

export function QrImage({ svg, alt }: { svg: string; alt: string }) {
  return (
    <img
      className={styles.qr}
      src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`}
      alt={alt}
    />
  )
}
