/**
 * "Kapanışlar" tab of Saha Detay (P3-Hi3, #132). Owner: Hilana (hilananassar).
 * Yönetici and Teknik Personel define a closure; reservations inside it are postponed by the
 * server (one make-up hour and one notification per member). The list shows the area's closures.
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useSearchParams } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import { Button } from '../../shared/ui/Button'
import { DateTimeInput, Field, Textarea } from '../../shared/ui/Field'
import { ClockIcon, PlusIcon } from '../../shared/ui/icons'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { Pagination, Table, type Column } from '../../shared/ui/Table'
import { useToast } from '../../shared/ui/toast-context'
import { Toolbar } from '../../shared/ui/Toolbar'
import { useDeletable } from '../records/deletable'
import { DeleteRecord } from '../records/DeleteRecord'
import {
  CLOSURE_PAGE_SIZE,
  CLOSURE_REASON_MAX,
  closureFormSchema,
  closureKeys,
  closuresApi,
  istanbulLocalToIso,
  type Closure,
  type ClosureFormInput,
  type ClosureFormValues,
} from './closures'
import styles from './Facilities.module.css'

const FORM_FIELDS = ['starts_at', 'ends_at', 'reason'] as const

const baseColumns: Column<Closure>[] = [
  { key: 'start', header: 'Başlangıç', render: (row) => formatDateTime(row.starts_at) },
  { key: 'end', header: 'Bitiş', render: (row) => formatDateTime(row.ends_at) },
  { key: 'reason', header: 'Gerekçe', render: (row) => row.reason },
  { key: 'by', header: 'Oluşturan', render: (row) => row.created_by_name },
]

export function ClosuresSection({ facilityId }: { facilityId: number }) {
  const [page, setPage] = useState(1)
  // "Kapanış Ekle" on the dashboard opens the form with ?yeni=1.
  const [params] = useSearchParams()
  const [adding, setAdding] = useState(params.get('yeni') === '1')
  const closures = useQuery({
    queryKey: closureKeys.list(facilityId, page),
    queryFn: ({ signal }) => closuresApi.list(facilityId, page, signal),
    placeholderData: keepPreviousData,
  })
  // Only a closure that has not started and postponed nothing.
  const deletable = useDeletable(
    'closures',
    closures.data?.items.map((row) => row.closure_id),
  )
  const columns =
    deletable.size === 0
      ? baseColumns
      : [
          ...baseColumns,
          {
            key: 'actions',
            header: 'İşlemler',
            align: 'actions' as const,
            render: (row: Closure) => (
              <DeleteRecord
                kind="closures"
                id={row.closure_id}
                name={row.reason}
                listKey={closureKeys.all}
                deletable={deletable}
              />
            ),
          },
        ]

  let body
  if (closures.isPending) {
    body = <Skeleton lines={4} label="Kapanışlar yükleniyor" />
  } else if (closures.isError) {
    body = (
      <ErrorState onRetry={() => void closures.refetch()}>
        {closures.error instanceof ApiError ? closures.error.message : undefined}
      </ErrorState>
    )
  } else if (closures.data.items.length === 0) {
    body = (
      <EmptyState icon={<ClockIcon />} title="Kapanış yok" level={3}>
        Bu alan için tanımlanmış kapanış aralığı yok.
      </EmptyState>
    )
  } else {
    body = (
      <div aria-busy={closures.isFetching || undefined} className={styles.results}>
        <Table
          columns={columns}
          rows={closures.data.items}
          rowKey={(row) => row.closure_id}
          caption="Kapanışlar"
        />
        <Pagination
          total={closures.data.total}
          page={closures.data.page}
          pageSize={CLOSURE_PAGE_SIZE}
          ofNoun="kapanıştan"
          onPageChange={setPage}
        />
      </div>
    )
  }

  return (
    <>
      <Toolbar>
        <Button icon={<PlusIcon />} onClick={() => setAdding(true)}>
          Kapanış ekle
        </Button>
      </Toolbar>
      {body}
      {adding ? (
        <ClosureFormModal
          facilityId={facilityId}
          onSaved={() => setPage(1)}
          onClose={() => setAdding(false)}
        />
      ) : null}
    </>
  )
}

interface ClosureFormModalProps {
  facilityId: number
  onSaved: () => void
  onClose: () => void
}

function ClosureFormModal({ facilityId, onSaved, onClose }: ClosureFormModalProps) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [failure, setFailure] = useState<ApiError | null>(null)
  const {
    register,
    handleSubmit,
    setError,
    setFocus,
    formState: { errors },
  } = useForm<ClosureFormInput, unknown, ClosureFormValues>({
    resolver: zodResolver(closureFormSchema),
    defaultValues: { starts_at: '', ends_at: '', reason: '' },
  })

  const save = useMutation({
    mutationFn: (values: ClosureFormValues) =>
      closuresApi.create({
        facility_id: facilityId,
        starts_at: istanbulLocalToIso(values.starts_at),
        ends_at: istanbulLocalToIso(values.ends_at),
        reason: values.reason,
      }),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: closureKeys.all })
      toast.show(`${saved.postponed_count} randevu ertelendi.`)
      onSaved()
      onClose()
    },
    onError: (error) => {
      const apiError =
        error instanceof ApiError
          ? error
          : new ApiError(0, { code: 'UNKNOWN', message: 'Beklenmeyen bir hata oluştu.' })
      const invalid = FORM_FIELDS.filter((name) => apiError.fieldErrors[name])
      if (invalid.length > 0) {
        for (const name of invalid) setError(name, { message: apiError.fieldErrors[name] })
        setFocus(invalid[0])
        return
      }
      setFailure(apiError)
    },
  })

  return (
    <Modal
      open
      onClose={save.isPending ? () => undefined : onClose}
      title="Kapanış ekle"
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
          <InlineAlert tone="danger" title="Kapanış kaydedilemedi. " rule={failure.rule}>
            {failure.message}
          </InlineAlert>
        ) : null}
        <p className={styles.current}>
          Aralıktaki aktif randevular ertelenir; etkilenen her üyeye bir kez 1 saat telafi hakkı ve
          bildirim gider. Saatler İstanbul saatidir.
        </p>
        <Field label="Başlangıç tarihi ve saati" error={errors.starts_at?.message}>
          <DateTimeInput {...register('starts_at')} />
        </Field>
        <Field label="Bitiş tarihi ve saati" error={errors.ends_at?.message}>
          <DateTimeInput {...register('ends_at')} />
        </Field>
        <Field
          label="Kapanış gerekçesi"
          error={errors.reason?.message}
          hint={`Üyelere gösterilir; en fazla ${CLOSURE_REASON_MAX} karakter.`}
        >
          <Textarea rows={3} {...register('reason')} />
        </Field>
      </form>
    </Modal>
  )
}
