import type { Tone } from '../../shared/ui/tone'
import type { ErasureStatus } from './api'

export const erasureStatusLabel: Record<ErasureStatus, string> = {
  BEKLIYOR: 'Bekliyor',
  ONAYLANDI: 'Onaylandı',
  REDDEDILDI: 'Reddedildi',
}
export const erasureStatusTone: Record<ErasureStatus, Tone> = {
  BEKLIYOR: 'warning',
  ONAYLANDI: 'success',
  REDDEDILDI: 'danger',
}
