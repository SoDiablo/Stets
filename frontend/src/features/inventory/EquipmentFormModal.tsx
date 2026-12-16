/**
 * "Yeni Ürün Ekle" and "Ürünü Düzenle" forms in a modal (FR-06). Depo Sorumlusu only.
 * Owner: Lina (Linassar) - [L3] #11.
 *
 * Render it only while open, with a `key` per product, so every opening starts from fresh values.
 * New product: name, category, track type, unit, minimum stock, optional initial quantity (saved
 * as a stock entry); a serial-numbered unit also needs its unique serial number and is counted in
 * "adet" (D-12). Editing changes only name, category, unit and minimum stock - never the stock.
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState, type ReactNode } from 'react'
import {
  useForm,
  useWatch,
  Controller,
  type FieldValues,
  type Path,
  type UseFormReturn,
} from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { formatNumber } from '../../shared/format'
import { trackTypeLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { Field, Input, Select } from '../../shared/ui/Field'
import { NumberField } from '../../shared/ui/NumberField'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import {
  SERIAL_UNIT,
  categoriesApi,
  equipmentApi,
  inventoryKeys,
  type Category,
  type Equipment,
} from './api'
import {
  equipmentCreateSchema,
  equipmentUpdateSchema,
  type EquipmentCreateInput,
  type EquipmentCreateValues,
  type EquipmentUpdateInput,
  type EquipmentUpdateValues,
} from './equipment-schema'
import styles from './Inventory.module.css'

export interface EquipmentFormModalProps {
  /** The product being edited; omitted for a new one. */
  equipment?: Equipment
  onClose: () => void
}

export function EquipmentFormModal({ equipment, onClose }: EquipmentFormModalProps) {
  return equipment ? (
    <EditEquipmentModal equipment={equipment} onClose={onClose} />
  ) : (
    <CreateEquipmentModal onClose={onClose} />
  )
}

function asApiError(error: unknown): ApiError {
  return error instanceof ApiError
    ? error
    : new ApiError(0, { code: 'UNKNOWN', message: 'Beklenmeyen bir hata oluştu.' })
}

/** 400/409 with field messages go under their fields; anything else above the form. */
function useSaveFailure<Values extends FieldValues>(
  form: Pick<UseFormReturn<Values>, 'setError' | 'setFocus'>,
  fields: readonly Path<Values>[],
) {
  const [failure, setFailure] = useState<ApiError | null>(null)
  const onError = (error: unknown) => {
    const apiError = asApiError(error)
    const fieldErrors = apiError.fieldErrors
    const invalid = fields.filter((name) => fieldErrors[name])
    if (invalid.length > 0) {
      for (const name of invalid) form.setError(name, { message: fieldErrors[name] })
      form.setFocus(invalid[0])
      return
    }
    setFailure(apiError)
  }
  return { failure, setFailure, onError }
}

function useCategories() {
  return useQuery({
    queryKey: inventoryKeys.categories,
    queryFn: ({ signal }) => categoriesApi.list(signal),
  })
}

function CategoryOptions({
  categories,
  current,
}: {
  categories: Category[] | undefined
  /** The product's own category: shown even before the list has loaded. */
  current?: Equipment['category']
}) {
  const list: Pick<Category, 'category_id' | 'category_name'>[] =
    categories ?? (current ? [current] : [])
  return (
    <>
      <option value="">Seçin</option>
      {list.map((category) => (
        <option key={category.category_id} value={String(category.category_id)}>
          {category.category_name}
        </option>
      ))}
    </>
  )
}

function FormModal({
  title,
  submitLabel,
  formId,
  busy,
  onClose,
  children,
}: {
  title: string
  submitLabel: string
  formId: string
  busy: boolean
  onClose: () => void
  children: ReactNode
}) {
  return (
    <Modal
      open
      onClose={busy ? () => undefined : onClose}
      title={title}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} busy={busy} busyText="Kaydediliyor…">
            {submitLabel}
          </Button>
        </>
      }
    >
      {children}
    </Modal>
  )
}

const CREATE_FIELDS = [
  'name',
  'category_id',
  'track_type',
  'serial_no',
  'unit',
  'min_stock',
  'initial_qty',
] as const

function CreateEquipmentModal({ onClose }: { onClose: () => void }) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const categories = useCategories()

  const form = useForm<EquipmentCreateInput, unknown, EquipmentCreateValues>({
    resolver: zodResolver(equipmentCreateSchema),
    defaultValues: {
      name: '',
      category_id: '',
      track_type: 'SAYIMLI',
      serial_no: '',
      unit: SERIAL_UNIT,
      min_stock: '0',
      initial_qty: '0',
    },
  })
  const {
    register,
    handleSubmit,
    setValue,
    control,
    formState: { errors },
  } = form
  const { failure, setFailure, onError } = useSaveFailure(form, CREATE_FIELDS)
  const serial = useWatch({ control, name: 'track_type' }) === 'SERINO'

  const save = useMutation({
    mutationFn: (values: EquipmentCreateValues) => equipmentApi.create(values),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: inventoryKeys.equipment })
      toast.show(
        saved.stock_qty > 0
          ? `Ürün eklendi: ${saved.name}. Stok: ${formatNumber(saved.stock_qty)} ${saved.unit}.`
          : `Ürün eklendi: ${saved.name}.`,
      )
      onClose()
    },
    onError,
  })

  const trackType = register('track_type')

  return (
    <FormModal
      title="Yeni Ürün Ekle"
      submitLabel="Ürünü Kaydet"
      formId={formId}
      busy={save.isPending}
      onClose={onClose}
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
          <InlineAlert tone="danger" title="Ürün eklenemedi. " rule={failure.rule}>
            {failure.message}
          </InlineAlert>
        ) : null}

        <Field label="Ürün adı" error={errors.name?.message}>
          <Input autoComplete="off" {...register('name')} />
        </Field>

        <Field
          label="Kategori"
          error={errors.category_id?.message}
          hint={
            categories.isError
              ? 'Kategoriler yüklenemedi.'
              : categories.data?.length === 0
                ? 'Önce Kategoriler sekmesinden bir kategori ekleyin.'
                : undefined
          }
        >
          <Select {...register('category_id')}>
            <CategoryOptions categories={categories.data} />
          </Select>
        </Field>

        <div className={styles.row}>
          <Field label="Takip türü" error={errors.track_type?.message}>
            <Select
              {...trackType}
              onChange={(event) => {
                void trackType.onChange(event)
                if (event.target.value === 'SERINO') {
                  setValue('unit', SERIAL_UNIT, { shouldValidate: false })
                }
              }}
            >
              <option value="SAYIMLI">{trackTypeLabel.SAYIMLI}</option>
              <option value="SERINO">{trackTypeLabel.SERINO}</option>
            </Select>
          </Field>
          <Field
            label="Birim"
            error={errors.unit?.message}
            hint={serial ? 'Seri numaralı ürün tek adettir.' : undefined}
          >
            <Input autoComplete="off" readOnly={serial} {...register('unit')} />
          </Field>
        </div>

        {serial ? (
          <Field
            label="Seri numarası"
            error={errors.serial_no?.message}
            hint="Her seri numarası yalnız bir üründe kullanılabilir."
          >
            <Input autoComplete="off" {...register('serial_no')} />
          </Field>
        ) : null}

        <div className={styles.row}>
          <Controller
            control={control}
            name="min_stock"
            render={({ field }) => (
              <NumberField
                label="Minimum stok"
                ariaLabel="Minimum stok"
                value={field.value}
                onChange={field.onChange}
                error={errors.min_stock?.message}
                min={0}
                clampOnBlur={false}
              />
            )}
          />
          <Controller
            control={control}
            name="initial_qty"
            render={({ field }) => (
              <NumberField
                label="Başlangıç miktarı"
                ariaLabel="Başlangıç miktarı"
                value={field.value}
                onChange={field.onChange}
                error={errors.initial_qty?.message}
                hint={serial ? '0 veya 1.' : 'Stok girişi olarak kaydedilir.'}
                min={0}
                max={serial ? 1 : undefined}
                clampOnBlur={false}
              />
            )}
          />
        </div>
      </form>
    </FormModal>
  )
}

const UPDATE_FIELDS = ['name', 'category_id', 'unit', 'min_stock'] as const

function EditEquipmentModal({ equipment, onClose }: { equipment: Equipment; onClose: () => void }) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const categories = useCategories()
  const serial = equipment.track_type === 'SERINO'

  const form = useForm<EquipmentUpdateInput, unknown, EquipmentUpdateValues>({
    resolver: zodResolver(equipmentUpdateSchema),
    defaultValues: {
      name: equipment.name,
      category_id: String(equipment.category.category_id),
      unit: equipment.unit,
      min_stock: String(equipment.min_stock),
    },
  })
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = form
  const { failure, setFailure, onError } = useSaveFailure(form, UPDATE_FIELDS)

  const save = useMutation({
    mutationFn: (values: EquipmentUpdateValues) =>
      equipmentApi.update(equipment.equipment_id, values),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: inventoryKeys.equipment })
      toast.show(`Değişiklikler kaydedildi: ${saved.name}.`)
      onClose()
    },
    onError,
  })

  return (
    <FormModal
      title="Ürünü Düzenle"
      submitLabel="Değişiklikleri Kaydet"
      formId={formId}
      busy={save.isPending}
      onClose={onClose}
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
          <InlineAlert tone="danger" title="Değişiklik kaydedilemedi. " rule={failure.rule}>
            {failure.message}
          </InlineAlert>
        ) : null}

        <p className={styles.fixed}>
          {trackTypeLabel[equipment.track_type]}
          {equipment.serial_no ? ` · Seri No: ${equipment.serial_no}` : ''} · Stok:{' '}
          <b>
            {formatNumber(equipment.stock_qty)} {equipment.unit}
          </b>
          <br />
          Stok miktarı burada değiştirilmez; stok hareketleriyle değişir.
        </p>

        <Field label="Ürün adı" error={errors.name?.message}>
          <Input autoComplete="off" {...register('name')} />
        </Field>

        <Field label="Kategori" error={errors.category_id?.message}>
          <Select {...register('category_id')}>
            <CategoryOptions categories={categories.data} current={equipment.category} />
          </Select>
        </Field>

        <div className={styles.row}>
          <Field
            label="Birim"
            error={errors.unit?.message}
            hint={serial ? 'Seri numaralı ürün tek adettir.' : undefined}
          >
            <Input autoComplete="off" readOnly={serial} {...register('unit')} />
          </Field>
          <Field label="Minimum stok" error={errors.min_stock?.message}>
            <Input inputMode="numeric" autoComplete="off" {...register('min_stock')} />
          </Field>
        </div>
      </form>
    </FormModal>
  )
}
