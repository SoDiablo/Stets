/**
 * Pasife Al / Aktifleştir for a product (FR-06, D-14: instead of a delete icon).
 * Owner: Lina (Linassar) - [L3] #11.
 *
 * Making a product passive asks first (design reference: "Ürün pasife alınsın mı?"); activating
 * does not. A scrapped (HURDA) unit offers neither (BR-14).
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ApiError } from '../../shared/api/client'
import {
  equipmentStatusLabel,
  equipmentStatusTone,
  stockStateLabel,
  stockStateTone,
} from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { ConfirmDialog } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { equipmentApi, inventoryKeys, type Equipment } from './api'

/** Durum: a passive or scrapped product shows that status, otherwise its stock state (D-17). */
export function EquipmentStateBadge({ equipment }: { equipment: Equipment }) {
  if (equipment.status !== 'AKTIF') {
    return (
      <Badge tone={equipmentStatusTone[equipment.status]}>
        {equipmentStatusLabel[equipment.status]}
      </Badge>
    )
  }
  return (
    <Badge tone={stockStateTone[equipment.stock_state]}>
      {stockStateLabel[equipment.stock_state]}
    </Badge>
  )
}

function useEquipmentStatus(onDone?: () => void) {
  const toast = useToast()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ equipment, status }: { equipment: Equipment; status: 'AKTIF' | 'PASIF' }) =>
      equipmentApi.setStatus(equipment.equipment_id, status),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: inventoryKeys.equipment })
      toast.show(
        saved.status === 'PASIF' ? `${saved.name} pasife alındı.` : `${saved.name} yeniden aktif.`,
      )
      onDone?.()
    },
    onError: (error) => {
      toast.show(error instanceof ApiError ? error.message : 'Durum değiştirilemedi.', 'error')
      onDone?.()
    },
  })
}

export function PassivateDialog({
  equipment,
  onClose,
}: {
  equipment: Equipment
  onClose: () => void
}) {
  const change = useEquipmentStatus(onClose)
  return (
    <ConfirmDialog
      open
      title="Ürün pasife alınsın mı?"
      confirmLabel="Pasife Al"
      busy={change.isPending}
      onConfirm={() => change.mutate({ equipment, status: 'PASIF' })}
      onCancel={change.isPending ? () => undefined : onClose}
    >
      {equipment.name} pasife alınırsa zimmet ve stok çıkışı için seçilemez. Hareket geçmişi
      korunur. İstediğiniz zaman tekrar aktifleştirebilirsiniz.
    </ConfirmDialog>
  )
}

/** "Pasife Al" (asks first) for an active product, "Aktifleştir" for a passive one. */
export function StatusAction({
  equipment,
  onPassivate,
  compact = false,
}: {
  equipment: Equipment
  onPassivate: (equipment: Equipment) => void
  compact?: boolean
}) {
  const activate = useEquipmentStatus()
  if (equipment.status === 'HURDA') return null
  if (equipment.status === 'PASIF') {
    return (
      <Button
        variant={compact ? 'ghost' : 'secondary'}
        aria-label={compact ? `${equipment.name}: aktifleştir` : undefined}
        busy={activate.isPending}
        busyText="Aktifleştiriliyor…"
        onClick={() => activate.mutate({ equipment, status: 'AKTIF' })}
      >
        Aktifleştir
      </Button>
    )
  }
  return (
    <Button
      variant={compact ? 'ghost' : 'secondary'}
      aria-label={compact ? `${equipment.name}: pasife al` : undefined}
      onClick={() => onPassivate(equipment)}
    >
      Pasife Al
    </Button>
  )
}
