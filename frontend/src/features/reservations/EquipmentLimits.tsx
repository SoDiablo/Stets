/** Azami ekipman adetleri: most units of a product one booking may request, per area type. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState, type FormEvent } from 'react'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Field, Select } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { NumberField } from '../../shared/ui/NumberField'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { Table, type Column } from '../../shared/ui/Table'
import { useToast } from '../../shared/ui/toast-context'
import { SearchInput } from '../../shared/ui/Toolbar'
import { areaTypeLabel, type AreaType } from '../facilities/area-types'
import { equipmentApi, inventoryKeys } from '../inventory/api'
import { equipmentLimitsApi, reservationKeys, type EquipmentLimit } from './api'
import styles from './Reservations.module.css'

const COURT_TYPES: readonly AreaType[] = ['HALI_SAHA', 'BASKETBOL', 'TENIS', 'VOLEYBOL']

export function EquipmentLimits() {
  /** A limit to change, 'new' to add one. */
  const [editing, setEditing] = useState<EquipmentLimit | 'new' | null>(null)
  const limits = useQuery({
    queryKey: reservationKeys.equipmentLimits,
    queryFn: ({ signal }) => equipmentLimitsApi.list(signal),
  })
  const columns: Column<EquipmentLimit>[] = [
    { key: 'area', header: 'Alan Türü', render: (item) => areaTypeLabel[item.area_type] },
    { key: 'product', header: 'Ürün', render: (item) => item.equipment_name },
    { key: 'max', header: 'Azami Adet', render: (item) => `${item.max_qty} ${item.unit}` },
    {
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (item) => (
        <Button
          variant="ghost"
          aria-label={`${areaTypeLabel[item.area_type]}, ${item.equipment_name}: düzenle`}
          onClick={() => setEditing(item)}
        >
          Düzenle
        </Button>
      ),
    },
  ]

  let body
  if (limits.isPending) {
    body = <Skeleton lines={3} label="Azami adetler yükleniyor" />
  } else if (limits.isError) {
    body = (
      <ErrorState onRetry={() => void limits.refetch()}>
        {limits.error instanceof ApiError ? limits.error.message : undefined}
      </ErrorState>
    )
  } else if (limits.data.length === 0) {
    body = (
      <EmptyState level={3} title="Azami adet belirlenmedi">
        Üyeler randevu alırken yalnızca burada azami adedi belirlenen ürünleri isteyebilir.
      </EmptyState>
    )
  } else {
    body = (
      <Table
        columns={columns}
        rows={limits.data}
        rowKey={(item) => `${item.area_type}-${item.equipment_id}`}
        caption="Azami ekipman adetleri"
      />
    )
  }

  return (
    <Card
      title="Azami ekipman adetleri"
      action={
        <Button variant="secondary" onClick={() => setEditing('new')}>
          Ürün Ekle
        </Button>
      }
    >
      {body}
      {editing ? (
        <LimitModal limit={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />
      ) : null}
    </Card>
  )
}

function LimitModal({ limit, onClose }: { limit: EquipmentLimit | null; onClose: () => void }) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [areaType, setAreaType] = useState<AreaType>(limit?.area_type ?? 'HALI_SAHA')
  const [search, setSearch] = useState('')
  const [equipmentId, setEquipmentId] = useState(limit ? String(limit.equipment_id) : '')
  const [maxQty, setMaxQty] = useState(String(limit?.max_qty ?? 1))
  const [missing, setMissing] = useState(false)
  const filters = { page: 1, q: search, category_id: '', stock_state: '', passive: false } as const
  const products = useQuery({
    queryKey: inventoryKeys.equipmentList(filters),
    queryFn: ({ signal }) => equipmentApi.list(filters, signal),
    enabled: !limit,
  })
  const save = useMutation({
    mutationFn: equipmentLimitsApi.save,
    onSuccess: () => {
      toast.show('Azami adet kaydedildi.')
      onClose()
      return queryClient.invalidateQueries({ queryKey: reservationKeys.all })
    },
  })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    setMissing(!equipmentId)
    if (!equipmentId) return
    save.mutate({
      area_type: areaType,
      equipment_id: Number(equipmentId),
      max_qty: Number(maxQty),
    })
  }

  return (
    <Modal
      open
      onClose={save.isPending ? () => undefined : onClose}
      title={limit ? 'Azami adedi düzenle' : 'Azami adet ekle'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} busy={save.isPending} busyText="Kaydediliyor…">
            Kaydet
          </Button>
        </>
      }
    >
      <form id={formId} className={styles.form} noValidate onSubmit={submit}>
        {save.error ? (
          <InlineAlert tone="danger" title="Azami adet kaydedilemedi. ">
            {save.error instanceof ApiError
              ? (Object.values(save.error.fieldErrors)[0] ?? save.error.message)
              : 'Beklenmeyen bir hata oluştu.'}
          </InlineAlert>
        ) : null}
        {limit ? (
          <p className={styles.summary}>
            <strong>{limit.equipment_name}</strong>
            <span>{areaTypeLabel[limit.area_type]}</span>
          </p>
        ) : (
          <>
            <Field label="Alan türü">
              <Select
                value={areaType}
                onChange={(event) => setAreaType(event.target.value as AreaType)}
              >
                {COURT_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {areaTypeLabel[type]}
                  </option>
                ))}
              </Select>
            </Field>
            <SearchInput
              label="Ürün ara"
              placeholder="Ürün adı ara"
              onSearch={(text) => {
                setSearch(text)
                setEquipmentId('')
              }}
            />
            <Field
              label="Ürün"
              hint={products.isError ? 'Ürünler yüklenemedi. Aramayı tekrar deneyin.' : undefined}
              error={missing && !equipmentId ? 'Ürün seçin.' : undefined}
            >
              <Select value={equipmentId} onChange={(event) => setEquipmentId(event.target.value)}>
                <option value="">Ürün seçin</option>
                {(products.data?.items ?? [])
                  .filter((product) => product.status === 'AKTIF')
                  .map((product) => (
                    <option key={product.equipment_id} value={product.equipment_id}>
                      {product.serial_no ? `${product.name} (${product.serial_no})` : product.name}
                    </option>
                  ))}
              </Select>
            </Field>
          </>
        )}
        <NumberField
          label="Azami adet"
          value={maxQty}
          onChange={setMaxQty}
          min={1}
          hint="Bir randevuda en fazla istenebilecek adet."
        />
      </form>
    </Modal>
  )
}
