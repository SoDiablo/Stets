/**
 * "Abonelikler" page body (P3-L1, #125) for Yönetici and Teknik Personel.
 *
 * Presentational: the list page, the filters and the actions come in as props; the data comes
 * from SubscriptionsPage (the container). Not routed yet: the route, the sidebar entry and the
 * permission are shared files and wait for Kusai.
 */
import { useState } from 'react'
import type { Page as ApiPage } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { PlusIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { Pagination } from '../../shared/ui/Table'
import { SubscriptionFilters } from './SubscriptionFilters'
import { SubscriptionList } from './SubscriptionList'
import styles from './Subscriptions.module.css'
import {
  EMPTY_FILTERS,
  type RemoteData,
  type SubscriptionFilters as Filters,
  type SubscriptionListItem,
} from './types'

export interface SubscriptionsViewProps {
  list: RemoteData<ApiPage<SubscriptionListItem>>
  filters: Filters
  onFiltersChange: (next: Filters) => void
  onPageChange: (page: number) => void
  onCreate: () => void
  onOpen: (item: SubscriptionListItem) => void
}

const filtered = (filters: Filters) =>
  filters.q !== '' || filters.type !== '' || filters.status !== '' || filters.payment !== ''

export function SubscriptionsView({
  list,
  filters,
  onFiltersChange,
  onPageChange,
  onCreate,
  onOpen,
}: SubscriptionsViewProps) {
  // Changing the key clears the search box when "Filtreleri Temizle" is used.
  const [searchKey, setSearchKey] = useState(0)

  let body
  if (list.state === 'pending') {
    body = <Skeleton lines={6} label="Abonelikler yükleniyor" />
  } else if (list.state === 'error') {
    body = <ErrorState onRetry={list.onRetry}>{list.message}</ErrorState>
  } else if (list.data.items.length === 0 && filtered(filters)) {
    body = (
      <NoResults
        query={filters.q || undefined}
        noun="abonelik"
        onClear={() => {
          onFiltersChange(EMPTY_FILTERS)
          setSearchKey((key) => key + 1)
        }}
      />
    )
  } else if (list.data.items.length === 0) {
    body = (
      <EmptyState title="Henüz abonelik yok">
        Üye hesaplarına "Yeni Abonelik" ile sınırsız veya paket abonelik tanımlayabilirsiniz.
      </EmptyState>
    )
  } else {
    body = (
      <div aria-busy={list.refreshing || undefined} className={styles.results}>
        <SubscriptionList items={list.data.items} onOpen={onOpen} />
        <Pagination
          total={list.data.total}
          page={list.data.page}
          pageSize={list.data.page_size}
          ofNoun="abonelikten"
          onPageChange={onPageChange}
        />
      </div>
    )
  }

  return (
    <Page
      title="Abonelikler"
      breadcrumb={[{ label: 'Abonelikler' }]}
      actions={
        <Button icon={<PlusIcon />} onClick={onCreate}>
          Yeni Abonelik
        </Button>
      }
    >
      <Card>
        <SubscriptionFilters value={filters} onChange={onFiltersChange} searchKey={searchKey} />
        {body}
      </Card>
    </Page>
  )
}
