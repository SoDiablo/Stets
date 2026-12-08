import { Skeleton } from '../../shared/ui/States'

/** Shown while a lazily loaded page's code arrives (also on the very first load). */
export function RouteFallback() {
  return (
    <div style={{ maxWidth: 480, margin: '15vh auto' }}>
      <Skeleton lines={3} label="Sayfa yükleniyor" />
    </div>
  )
}
