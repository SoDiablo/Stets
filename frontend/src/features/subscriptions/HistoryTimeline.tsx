/** "Geçmiş" (#175): what happened to a subscription or a member, newest first. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { formatDateTime } from '../../shared/format'
import { Badge } from '../../shared/ui/Badge'
import { Select } from '../../shared/ui/Field'
import { ErrorState, Skeleton } from '../../shared/ui/States'
import { Pagination } from '../../shared/ui/Table'
import type { Tone } from '../../shared/ui/tone'
import { Toolbar } from '../../shared/ui/Toolbar'
import {
  HISTORY_PAGE_SIZE,
  historyKey,
  manageApi,
  type HistoryKind,
  type HistoryScope,
} from './manage-api'
import styles from './Subscriptions.module.css'
import { errorText } from './use-subscription-action'

const KINDS: Record<HistoryKind, { label: string; filter: string; tone: Tone }> = {
  ODEME: { label: 'Ödeme', filter: 'Ödemeler', tone: 'success' },
  SAAT: { label: 'Saat', filter: 'Saatler', tone: 'info' },
  NOT: { label: 'Not', filter: 'Notlar', tone: 'warning' },
  DEGISIKLIK: { label: 'Değişiklik', filter: 'Değişiklikler', tone: 'neutral' },
}

export function HistoryTimeline({ scope }: { scope: HistoryScope }) {
  const [kind, setKind] = useState<HistoryKind | ''>('')
  const [page, setPage] = useState(1)
  const query = useQuery({
    queryKey: historyKey(scope, kind, page),
    queryFn: ({ signal }) => manageApi.history(scope, kind, page, signal),
    placeholderData: keepPreviousData,
  })
  // The member has no notes to filter by.
  const kinds = (Object.keys(KINDS) as HistoryKind[]).filter(
    (code) => scope !== 'me' || code !== 'NOT',
  )
  // One subscription needs no name on every line.
  const named = scope === 'me' || 'member_user_id' in scope
  return (
    <>
      <Toolbar>
        <Select
          aria-label="Geçmiş türü"
          value={kind}
          onChange={(event) => {
            setKind(event.target.value as HistoryKind | '')
            setPage(1)
          }}
        >
          <option value="">Tüm olaylar</option>
          {kinds.map((code) => (
            <option key={code} value={code}>
              {KINDS[code].filter}
            </option>
          ))}
        </Select>
      </Toolbar>
      {query.isError ? (
        <ErrorState onRetry={() => void query.refetch()}>{errorText(query.error)}</ErrorState>
      ) : !query.data ? (
        <Skeleton lines={4} label="Geçmiş yükleniyor" />
      ) : query.data.items.length === 0 ? (
        <p className={styles.empty}>Bu türde bir kayıt yok.</p>
      ) : (
        <>
          <ul className={styles.rows} aria-label="Geçmiş" aria-busy={query.isPlaceholderData}>
            {query.data.items.map((event, index) => (
              <li key={`${event.at}-${index}`}>
                <span>
                  <strong>{event.text}</strong>
                  <span className={styles.muted}>
                    {[formatDateTime(event.at), event.actor, named ? event.subscription_name : null]
                      .filter(Boolean)
                      .join(' · ')}
                  </span>
                </span>
                <Badge tone={KINDS[event.kind].tone}>{KINDS[event.kind].label}</Badge>
              </li>
            ))}
          </ul>
          <Pagination
            total={query.data.total}
            page={page}
            pageSize={HISTORY_PAGE_SIZE}
            onPageChange={setPage}
          />
        </>
      )}
    </>
  )
}
