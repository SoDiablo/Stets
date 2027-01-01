/** Last step of a booking: staff pick the member, then the hour is confirmed. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState, type FormEvent } from 'react'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Field, Textarea } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { NumberField } from '../../shared/ui/NumberField'
import { useToast } from '../../shared/ui/toast-context'
import { SearchSelect } from '../../shared/ui/SearchSelect'
import { usePermission } from '../../shared/hooks/useAuth'
import { memberKeys, membersApi, type Member } from '../members/api'
import { UserFormModal } from '../users/UserFormModal'
import { reservationKeys, reservationsApi, type BookableArea, type Slot } from './api'
import { slotText } from './dates'
import { MemberCard } from './MemberCard'
import styles from './Reservations.module.css'

export interface BookingModalProps {
  area: BookableArea
  slot: Slot
  /** Yönetici / Teknik Personel book for a member; a member books for themself. */
  forMember: boolean
  onClose: () => void
  onBooked: () => void
}

const searchActive = async (text: string, signal: AbortSignal) => {
  const page = await membersApi.list(text, 1, signal)
  const items = page.items.filter((member) => member.is_active)
  return { ...page, items, total: page.total - (page.items.length - items.length) }
}

export function BookingModal({ area, slot, forMember, onClose, onBooked }: BookingModalProps) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const { hasRole } = usePermission()
  const [member, setMember] = useState<Member | null>(null)
  const [editing, setEditing] = useState(false)
  const [missing, setMissing] = useState(false)
  /** Quantity per product id, as typed. */
  const [wanted, setWanted] = useState<Record<number, string>>({})
  const [note, setNote] = useState('')
  const equipment = useQuery({
    queryKey: reservationKeys.equipment(area.facility_id),
    queryFn: ({ signal }) => reservationsApi.equipment(area.facility_id, signal),
  })
  const items = (equipment.data ?? [])
    .map(({ equipment_id }) => ({ equipment_id, quantity: Number(wanted[equipment_id] ?? 0) }))
    .filter(({ quantity }) => quantity > 0)
  const info = useQuery({
    queryKey: reservationKeys.member(member?.user_id ?? 0),
    queryFn: ({ signal }) => reservationsApi.member(member?.user_id ?? 0, signal),
    enabled: member !== null,
  })

  const create = useMutation({
    mutationFn: reservationsApi.create,
    onSuccess: (created) => {
      const waiting = created.equipment.some(({ status }) => status === 'BEKLIYOR')
      toast.show(
        `Randevu oluşturuldu: ${area.name}, ${slotText(slot)}.` +
          (waiting ? ' Ekipman talebi Depo onayını bekliyor.' : ''),
      )
      void queryClient.invalidateQueries({ queryKey: ['me'] })
      onBooked()
    },
    // Success or not, the table behind may be out of date (somebody took the hour).
    onSettled: () => void queryClient.invalidateQueries({ queryKey: reservationKeys.all }),
  })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setMissing(forMember && !member)
    if (forMember && !member) return
    create.mutate({
      facility_id: area.facility_id,
      starts_at: slot.starts_at,
      ...(member ? { member_user_id: member.user_id } : {}),
      ...(items.length > 0
        ? { equipment: items, ...(note.trim() ? { equipment_note: note.trim() } : {}) }
        : {}),
    })
  }

  return (
    <>
      <Modal
        open
        onClose={create.isPending ? () => undefined : onClose}
        title="Randevu oluşturulsun mu?"
        footer={
          <>
            <Button variant="secondary" onClick={onClose} disabled={create.isPending}>
              Vazgeç
            </Button>
            <Button type="submit" form={formId} busy={create.isPending} busyText="Kaydediliyor…">
              Randevuyu Oluştur
            </Button>
          </>
        }
      >
        <form id={formId} className={styles.form} noValidate onSubmit={submit}>
          {create.error ? (
            <InlineAlert tone="danger" title="Randevu oluşturulamadı. ">
              {create.error instanceof ApiError
                ? (Object.values(create.error.fieldErrors)[0] ?? create.error.message)
                : 'Beklenmeyen bir hata oluştu.'}
            </InlineAlert>
          ) : null}
          <p className={styles.summary}>
            <strong>{area.name}</strong>
            <span>{slotText(slot)}</span>
          </p>
          {forMember ? (
            <>
              <SearchSelect
                label="Üye"
                placeholder="Ad soyad, telefon veya e-posta"
                hint="Yalnızca aktif üye hesapları listelenir."
                error={missing && !member ? 'Randevunun sahibi olan üyeyi seçin.' : undefined}
                queryKey={memberKeys.search}
                search={searchActive}
                itemKey={(item) => item.user_id}
                renderItem={(item) => (
                  <>
                    <span>{item.full_name}</span>
                    <span className={styles.muted}>{item.phone ?? item.email}</span>
                  </>
                )}
                onSelect={setMember}
                onType={() => setMember(null)}
              />
              {member ? (
                <MemberCard
                  name={member.full_name}
                  info={info.data}
                  onEdit={hasRole('YONETICI') ? () => setEditing(true) : undefined}
                />
              ) : null}
              {info.isError ? (
                <InlineAlert tone="warning">
                  Üye bilgileri yüklenemedi. Randevuyu yine de oluşturabilirsiniz.
                </InlineAlert>
              ) : null}
            </>
          ) : null}
          {equipment.isError ? (
            <InlineAlert tone="warning" title="Ekipman listesi yüklenemedi. ">
              Randevuyu ekipmansız oluşturabilirsiniz.
            </InlineAlert>
          ) : null}
          {equipment.data?.length ? (
            <fieldset className={styles.equipment}>
              <legend>Ekipman (isteğe bağlı)</legend>
              {equipment.data.map((option) => (
                <NumberField
                  key={option.equipment_id}
                  label={`${option.name} (${option.unit})`}
                  value={wanted[option.equipment_id] ?? '0'}
                  onChange={(value) =>
                    setWanted((current) => ({ ...current, [option.equipment_id]: value }))
                  }
                  min={0}
                  max={option.max_qty}
                />
              ))}
              {items.length > 0 ? (
                <Field label="Depo notu (isteğe bağlı)">
                  <Textarea
                    rows={2}
                    maxLength={500}
                    placeholder="ör. 4 kişiyiz, 4 raket rica ederiz."
                    value={note}
                    onChange={(event) => setNote(event.target.value)}
                  />
                </Field>
              ) : null}
            </fieldset>
          ) : null}
          <p className={styles.note}>
            Telafi hakkı veya paket aboneliği varsa bu randevu için 1 saat kullanılır.
          </p>
        </form>
      </Modal>
      {editing && member ? (
        // Beside the booking dialog, not inside its form.
        <UserFormModal
          mode="edit"
          user={{ ...member, ...(info.data ?? {}) }}
          roles={[]}
          isSelf={false}
          onClose={() => {
            setEditing(false)
            void queryClient.invalidateQueries({ queryKey: memberKeys.all })
            void info.refetch()
          }}
        />
      ) : null}
    </>
  )
}
