/**
 * Stok Girişi, Stok Çıkışı and Stok Düzeltme in a modal (FR-08 … FR-10). Depo Sorumlusu only.
 * Owner: Lina (Linassar) - [L4] #12.
 *
 * Render it only while open, with a `key` per product and type, so it starts from fresh values.
 * After saving, every product and movement query is refreshed, so the list shows the new stock
 * at once (FR-09); the toast states the new stock (design reference §4 Toast).
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useMemo, useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { formatNumber } from '../../shared/format'
import { Button } from '../../shared/ui/Button'
import { Field, Select, Textarea } from '../../shared/ui/Field'
import { NumberField } from '../../shared/ui/NumberField'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { inventoryKeys, movementsApi, type Equipment, type ManualMovementType } from './api'
import {
  movementFormSchema,
  type MovementFormInput,
  type MovementFormValues,
} from './movement-schema'
import styles from './Inventory.module.css'

const TEXT: Record<
  ManualMovementType,
  { title: string; submit: string; done: string; failed: string }
> = {
  GIRIS: {
    title: 'Stok Girişi',
    submit: 'Girişi Kaydet',
    done: 'Stok girişi kaydedildi.',
    failed: 'Stok girişi kaydedilemedi. ',
  },
  CIKIS: {
    title: 'Stok Çıkışı',
    submit: 'Çıkışı Kaydet',
    done: 'Stok çıkışı kaydedildi.',
    failed: 'Stok çıkışı kaydedilemedi. ',
  },
  DUZELTME: {
    title: 'Stok Düzeltme',
    submit: 'Düzeltmeyi Kaydet',
    done: 'Stok düzeltmesi kaydedildi.',
    failed: 'Stok düzeltmesi kaydedilemedi. ',
  },
}

const FORM_FIELDS = ['quantity', 'direction', 'note'] as const

export interface StockMovementModalProps {
  equipment: Equipment
  movementType: ManualMovementType
  onClose: () => void
}

export function StockMovementModal({ equipment, movementType, onClose }: StockMovementModalProps) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [failure, setFailure] = useState<ApiError | null>(null)
  const text = TEXT[movementType]
  const correction = movementType === 'DUZELTME'
  const schema = useMemo(
    () => movementFormSchema(movementType, equipment),
    [movementType, equipment],
  )

  const {
    control,
    register,
    handleSubmit,
    setError,
    setFocus,
    formState: { errors },
  } = useForm<MovementFormInput, unknown, MovementFormValues>({
    resolver: zodResolver(schema),
    defaultValues: { quantity: '', direction: '', note: '' },
  })

  const save = useMutation({
    mutationFn: (values: MovementFormValues) =>
      movementsApi.create({
        equipment_id: equipment.equipment_id,
        movement_type: movementType,
        ...values,
      }),
    onSuccess: ({ equipment: updated }) => {
      void queryClient.invalidateQueries({ queryKey: inventoryKeys.equipment })
      void queryClient.invalidateQueries({ queryKey: inventoryKeys.movements })
      toast.show(`${text.done} Güncel stok: ${formatNumber(updated.stock_qty)} ${updated.unit}.`)
      onClose()
    },
    onError: (error) => {
      const apiError =
        error instanceof ApiError
          ? error
          : new ApiError(0, { code: 'UNKNOWN', message: 'Beklenmeyen bir hata oluştu.' })
      const fieldErrors = apiError.fieldErrors
      const invalid = FORM_FIELDS.filter((name) => fieldErrors[name])
      if (invalid.length > 0) {
        for (const name of invalid) setError(name, { message: fieldErrors[name] })
        setFocus(invalid[0])
        return
      }
      // 409 BR-01 / FR-06 / BR-05: the stock changed meanwhile or the product became passive.
      if (apiError.status === 409) {
        void queryClient.invalidateQueries({ queryKey: inventoryKeys.equipment })
      }
      setFailure(apiError)
    },
  })

  return (
    <Modal
      open
      onClose={save.isPending ? () => undefined : onClose}
      title={text.title}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} busy={save.isPending} busyText="Kaydediliyor…">
            {text.submit}
          </Button>
        </>
      }
    >
      <form
        id={formId}
        className={styles.form}
        noValidate
        onSubmit={handleSubmit((values) => {
          setFailure(null)
          save.mutate(values)
        })}
      >
        {failure ? (
          <InlineAlert tone="danger" title={text.failed} rule={failure.rule}>
            {failure.message}
          </InlineAlert>
        ) : null}

        <p className={styles.fixed}>
          {equipment.name}
          {equipment.serial_no ? ` · Seri No: ${equipment.serial_no}` : ''} · Mevcut stok:{' '}
          <b>
            {formatNumber(equipment.stock_qty)} {equipment.unit}
          </b>
        </p>

        {correction ? (
          <div className={styles.row}>
            <Field label="Yön" error={errors.direction?.message}>
              <Select {...register('direction')}>
                <option value="">Seçin</option>
                <option value="ARTI">Artır (+)</option>
                <option value="EKSI">Azalt (−)</option>
              </Select>
            </Field>
            {/* UI-6 / F1: the shared quantity input. */}
            <Controller
              control={control}
              name="quantity"
              render={({ field }) => (
                <NumberField
                  label={`Miktar (${equipment.unit})`}
                  ariaLabel={`Miktar (${equipment.unit})`}
                  value={field.value}
                  onChange={field.onChange}
                  error={errors.quantity?.message}
                  min={1}
                  clampOnBlur={false}
                />
              )}
            />
          </div>
        ) : (
          <Controller
            control={control}
            name="quantity"
            render={({ field }) => (
              <NumberField
                label={`Miktar (${equipment.unit})`}
                ariaLabel={`Miktar (${equipment.unit})`}
                value={field.value}
                onChange={field.onChange}
                error={errors.quantity?.message}
                min={1}
                clampOnBlur={false}
              />
            )}
          />
        )}

        <Field
          label="Açıklama"
          error={errors.note?.message}
          hint={correction ? 'Düzeltmenin nedenini yazın.' : 'İsteğe bağlı.'}
        >
          <Textarea rows={3} {...register('note')} />
        </Field>
      </form>
    </Modal>
  )
}
