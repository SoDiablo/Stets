/** Last step of a booking: staff pick the member, then the hour is confirmed. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState, type FormEvent } from 'react'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Field, Select, Textarea } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { NumberField } from '../../shared/ui/NumberField'
import { useToast } from '../../shared/ui/toast-context'
import { SearchInput } from '../../shared/ui/Toolbar'
import { memberKeys, membersApi } from '../members/api'
import { reservationKeys, reservationsApi, type BookableArea, type Slot } from './api'
import { slotText } from './dates'
import styles from './Reservations.module.css'

const MIN_SEARCH = 2

export interface BookingModalProps {
  area: BookableArea
  slot: Slot
  /** Yönetici / Teknik Personel book for a member; a member books for themself. */
  forMember: boolean
  onClose: () => void
  onBooked: () => void
}

export function BookingModal({ area, slot, forMember, onClose, onBooked }: BookingModalProps) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [search, setSearch] = useState('')
  const [memberId, setMemberId] = useState('')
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
  const searching = forMember && search.length >= MIN_SEARCH
  const members = useQuery({
    queryKey: memberKeys.list(search, 1),
    queryFn: ({ signal }) => membersApi.list(search, 1, signal),
    enabled: searching,
  })
  const options = searching ? (members.data?.items ?? []).filter((member) => member.is_active) : []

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
    setMissing(forMember && !memberId)
    if (forMember && !memberId) return
    create.mutate({
      facility_id: area.facility_id,
      starts_at: slot.starts_at,
      ...(forMember ? { member_user_id: Number(memberId) } : {}),
      ...(items.length > 0
        ? { equipment: items, ...(note.trim() ? { equipment_note: note.trim() } : {}) }
        : {}),
    })
  }

  let hint = 'Yalnızca aktif üye hesapları listelenir.'
  if (!searching) hint = 'Aramak için en az 2 harf yazın.'
  else if (members.isPending) hint = 'Üyeler aranıyor…'
  else if (members.isError) hint = 'Üyeler yüklenemedi. Aramayı tekrar deneyin.'
  else if (options.length === 0) hint = 'Bu aramaya uyan aktif üye yok.'

  return (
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
            <SearchInput
              label="Üye ara"
              placeholder="Ad soyad veya e-posta ara"
              onSearch={(text) => {
                setSearch(text)
                setMemberId('')
              }}
            />
            <Field
              label="Üye"
              hint={hint}
              error={missing && !memberId ? 'Randevunun sahibi olan üyeyi seçin.' : undefined}
            >
              <Select value={memberId} onChange={(event) => setMemberId(event.target.value)}>
                <option value="">Üye seçin</option>
                {options.map((member) => (
                  <option key={member.user_id} value={member.user_id}>
                    {member.full_name} ({member.email})
                  </option>
                ))}
              </Select>
            </Field>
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
  )
}
