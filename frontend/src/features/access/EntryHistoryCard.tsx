/** Giriş geçmişim: the member's own entries and exits of the last 48 hours. */
import { useQuery } from '@tanstack/react-query'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import { Badge } from '../../shared/ui/Badge'
import { Card } from '../../shared/ui/Card'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import rows from '../members/MemberPanel.module.css'
import { accessApi, accessKeys, methodLabel } from './api'

export function EntryHistoryCard() {
  const list = useQuery({
    queryKey: accessKeys.myHistory,
    queryFn: ({ signal }) => accessApi.myHistory(signal),
    refetchOnMount: 'always',
  })
  let body
  if (list.isPending) {
    body = <Skeleton lines={3} label="Giriş geçmişi yükleniyor" />
  } else if (list.isError) {
    body = (
      <ErrorState title="Giriş geçmişi yüklenemedi" onRetry={() => void list.refetch()}>
        {list.error instanceof ApiError ? list.error.message : undefined}
      </ErrorState>
    )
  } else if (list.data.length === 0) {
    body = (
      <EmptyState level={3} title="Son 48 saatte girişiniz yok">
        QR ile yaptığınız giriş ve çıkışlar burada listelenir.
      </EmptyState>
    )
  } else {
    body = (
      <ul className={rows.rows}>
        {list.data.map((visit) => (
          <li key={visit.visit_id} className={rows.row}>
            <div className={rows.rowText}>
              <h3>{visit.facility_name}</h3>
              <span>
                Giriş: {formatDateTime(visit.entered_at)} ({methodLabel[visit.entry_method]})
              </span>
              {visit.exited_at && visit.exit_method ? (
                <span>
                  Çıkış: {formatDateTime(visit.exited_at)} ({methodLabel[visit.exit_method]})
                </span>
              ) : null}
            </div>
            {visit.exited_at ? null : <Badge tone="success">İçeride</Badge>}
          </li>
        ))}
      </ul>
    )
  }
  return <Card title="Giriş geçmişim">{body}</Card>
}
