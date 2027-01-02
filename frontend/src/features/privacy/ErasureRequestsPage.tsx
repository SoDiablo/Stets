/** KVKK Talepleri — /kvkk-talepleri (#178). Yönetici approves (anonymizes) or rejects. */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Field, Select, Textarea } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { useToast } from '../../shared/ui/toast-context'
import { Toolbar } from '../../shared/ui/Toolbar'
import { privacyApi, privacyKeys, type ErasureRequest, type ErasureStatus } from './api'
import { erasureStatusLabel, erasureStatusTone } from './erasure-labels'
import styles from './Privacy.module.css'

interface Decision {
  kind: 'approve' | 'reject'
  request: ErasureRequest
}

export function ErasureRequestsPage() {
  // The dashboard opens the page with ?durum=BEKLIYOR.
  const [params] = useSearchParams()
  const [status, setStatus] = useState<ErasureStatus | ''>(
    params.get('durum') === 'BEKLIYOR' ? 'BEKLIYOR' : '',
  )
  const [page, setPage] = useState(1)
  const [decision, setDecision] = useState<Decision | null>(null)
  const requests = useQuery({
    queryKey: privacyKeys.requestList(status, page),
    queryFn: ({ signal }) => privacyApi.requests(status, page, signal),
    placeholderData: keepPreviousData,
  })

  const columns: Column<ErasureRequest>[] = [
    {
      key: 'member',
      header: 'Üye',
      render: (row) => (
        <CellText
          main={row.member_name}
          sub={
            row.status === 'BEKLIYOR' && row.open_assignments > 0
              ? `Açık zimmet: ${row.open_assignments}`
              : undefined
          }
        />
      ),
    },
    { key: 'created', header: 'Talep tarihi', render: (row) => formatDateTime(row.created_at) },
    { key: 'reason', header: 'Üyenin gerekçesi', render: (row) => row.reason ?? '—' },
    {
      key: 'status',
      header: 'Durum',
      render: (row) => (
        <Badge tone={erasureStatusTone[row.status]}>{erasureStatusLabel[row.status]}</Badge>
      ),
    },
    {
      key: 'decision',
      header: 'Karar',
      render: (row) =>
        row.decided_at ? (
          <CellText
            main={row.decision_reason ?? row.decided_by_name}
            sub={[row.decision_reason && row.decided_by_name, formatDateTime(row.decided_at)]
              .filter(Boolean)
              .join(', ')}
          />
        ) : (
          '—'
        ),
    },
    {
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (row) =>
        row.status === 'BEKLIYOR' ? (
          <>
            <Button
              variant="secondary"
              aria-label={`${row.member_name}: talebi onayla`}
              onClick={() => setDecision({ kind: 'approve', request: row })}
            >
              Onayla
            </Button>
            <Button
              variant="ghost"
              aria-label={`${row.member_name}: talebi reddet`}
              onClick={() => setDecision({ kind: 'reject', request: row })}
            >
              Reddet
            </Button>
          </>
        ) : null,
    },
  ]

  let body
  if (requests.isPending) {
    body = <Skeleton lines={5} label="Talepler yükleniyor" />
  } else if (requests.isError) {
    body = (
      <ErrorState onRetry={() => void requests.refetch()}>
        {requests.error instanceof ApiError ? requests.error.message : undefined}
      </ErrorState>
    )
  } else if (requests.data.items.length === 0) {
    body = (
      <EmptyState title="Talep yok">
        Üyelerin “Verilerim” sayfasından gönderdiği silme talepleri burada görünür.
      </EmptyState>
    )
  } else {
    body = (
      <>
        <Table
          columns={columns}
          rows={requests.data.items}
          rowKey={(row) => row.request_id}
          caption="KVKK talepleri"
        />
        <Pagination
          total={requests.data.total}
          page={requests.data.page}
          pageSize={requests.data.page_size}
          ofNoun="talepten"
          onPageChange={setPage}
        />
      </>
    )
  }

  return (
    <Page title="KVKK Talepleri" breadcrumb={[{ label: 'KVKK Talepleri' }]}>
      <Card>
        <Toolbar>
          <Select
            aria-label="Talep durumu"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as ErasureStatus | '')
              setPage(1)
            }}
          >
            <option value="">Tüm Talepler</option>
            {Object.entries(erasureStatusLabel).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </Toolbar>
        {body}
      </Card>
      {decision ? <DecisionDialog {...decision} onClose={() => setDecision(null)} /> : null}
    </Page>
  )
}

function DecisionDialog({ kind, request, onClose }: Decision & { onClose: () => void }) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [reason, setReason] = useState('')
  const approving = kind === 'approve'
  const decide = useMutation({
    mutationFn: () => privacyApi.decide(request.request_id, kind, reason.trim()),
    onSuccess: () => {
      toast.show(approving ? 'Üye anonimleştirildi.' : 'Talep reddedildi; üyeye bildirildi.')
      onClose()
      // The name changes on every screen that shows this member.
      if (approving) void queryClient.invalidateQueries({ predicate: isNotSession })
      else void queryClient.invalidateQueries({ queryKey: privacyKeys.requests })
    },
  })
  const blocked = approving && request.open_assignments > 0
  return (
    <Modal
      open
      onClose={decide.isPending ? () => undefined : onClose}
      title={approving ? 'Üye anonimleştirilsin mi?' : 'Talep reddedilsin mi?'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={decide.isPending}>
            Vazgeç
          </Button>
          <Button
            variant="danger"
            disabled={blocked || (!approving && reason.trim() === '')}
            onClick={() => decide.mutate()}
            busy={decide.isPending}
            busyText="Kaydediliyor…"
          >
            {approving ? 'Onayla ve Anonimleştir' : 'Talebi Reddet'}
          </Button>
        </>
      }
    >
      <div className={styles.form}>
        {decide.isError ? (
          <InlineAlert tone="danger" title="İşlem tamamlanamadı. ">
            {decide.error instanceof ApiError ? decide.error.message : 'Tekrar deneyin.'}
          </InlineAlert>
        ) : null}
        {blocked ? (
          <InlineAlert tone="warning" title="Üyenin açık zimmeti var. ">
            Ekipman iade alındıktan sonra onaylayabilirsiniz.
          </InlineAlert>
        ) : null}
        {approving ? (
          <>
            <p>
              <b>{request.member_name}</b> için:
            </p>
            <ul className={styles.list}>
              <li>Ad “Silinmiş Üye #{request.member_user_id}” olur; telefon ve e-posta silinir.</li>
              <li>Hesap kapanır, açık abonelikler ve gelecek randevular sona erer.</li>
              <li>Geçmiş randevular, ödemeler ve denetim kayıtları anonim adla kalır.</li>
            </ul>
            <p>Bu işlem geri alınamaz.</p>
          </>
        ) : (
          <p>{request.member_name} bu gerekçeyi bildirim olarak görür.</p>
        )}
        <Field label={approving ? 'Not (isteğe bağlı)' : 'Ret gerekçesi'}>
          <Textarea
            rows={3}
            maxLength={500}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </Field>
      </div>
    </Modal>
  )
}

const isNotSession = (query: { queryKey: readonly unknown[] }) => query.queryKey[0] !== 'auth'
