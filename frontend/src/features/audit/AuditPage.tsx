import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { auditApi, auditKeys } from './api'
import { formatDateTime } from '../../shared/format'
import { Card } from '../../shared/ui/Card'
import { EmptyState, Skeleton } from '../../shared/ui/States'
import { Page } from '../../shared/ui/Page'

const ACTION_LABELS: Record<string, string> = {
  LOGIN_SUCCESS: 'Giriş başarılı',
  LOGIN_FAILED: 'Giriş başarısız',
  STOCK_MOVEMENT_CREATED: 'Stok hareketi oluşturuldu',
  ASSIGNMENT_CREATED: 'Zimmet oluşturuldu',
  FACILITY_STATUS_CHANGED: 'Saha durumu değişti',
}

export function AuditPage() {
  const [filters, setFilters] = useState({ action: '', entity_type: '', page: 1 })
  const query = useQuery({
    queryKey: auditKeys.list(filters),
    queryFn: ({ signal }) => auditApi.list(filters, signal),
    placeholderData: keepPreviousData,
  })
  const items = query.data?.items ?? []
  return (
    <Page title="Denetim Kayıtları">
      <Card>
        <div style={{ display: 'flex', gap: '1rem', marginBottom: '1rem' }}>
          <input
            aria-label="İşlem ara"
            placeholder="İşlem kodu"
            value={filters.action}
            onChange={(event) => setFilters({ ...filters, action: event.target.value, page: 1 })}
          />
          <input
            aria-label="Varlık türü ara"
            placeholder="Varlık türü"
            value={filters.entity_type}
            onChange={(event) =>
              setFilters({ ...filters, entity_type: event.target.value, page: 1 })
            }
          />
        </div>
        {query.isPending ? <Skeleton lines={5} label="Denetim kayıtları yükleniyor" /> : null}
        {!query.isPending && items.length === 0 ? (
          <EmptyState title="Denetim kaydı bulunamadı">
            Filtreleri değiştirip tekrar deneyin.
          </EmptyState>
        ) : null}
        {items.length > 0 ? (
          <table>
            <caption>Denetim kayıtları</caption>
            <thead>
              <tr>
                <th>Tarih</th>
                <th>Kullanıcı</th>
                <th>İşlem</th>
                <th>Varlık</th>
                <th>Detay</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.audit_id}>
                  <td>{formatDateTime(item.created_at)}</td>
                  <td>{item.user_name ?? 'Bilinmeyen kullanıcı'}</td>
                  <td>
                    {ACTION_LABELS[item.action] ?? item.action}
                    <br />
                    <small>{item.action}</small>
                  </td>
                  <td>
                    {item.entity_type} #{item.entity_id ?? '—'}
                  </td>
                  <td>{item.details ? JSON.stringify(item.details) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </Card>
    </Page>
  )
}
