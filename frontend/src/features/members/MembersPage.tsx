/** Üyeler — /uyeler (P3-K1). Yönetici and Teknik Personel list and open member accounts. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import { userActiveLabel, userActiveTone } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { PlusIcon, UsersIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { Pagination, Table, type Column } from '../../shared/ui/Table'
import { SearchInput, Toolbar } from '../../shared/ui/Toolbar'
import { AccessPassModal } from '../access/AccessPassModal'
import styles from '../users/UsersPage.module.css'
import { memberKeys, membersApi, PAGE_SIZE, type Member } from './api'
import { MemberFormModal } from './MemberFormModal'

export function MembersPage() {
  const [filter, setFilter] = useState({ q: '', page: 1 })
  // Changing the key clears the search box when "Filtreleri Temizle" is used.
  const [searchKey, setSearchKey] = useState(0)
  const [adding, setAdding] = useState(false)
  const [passFor, setPassFor] = useState<Member | null>(null)
  const columns: Column<Member>[] = [
    { key: 'name', header: 'Ad Soyad', render: (member) => member.full_name },
    { key: 'email', header: 'E-posta', render: (member) => member.email },
    { key: 'phone', header: 'Telefon', render: (member) => member.phone ?? 'Telefon eksik' },
    {
      key: 'created',
      header: 'Kayıt Tarihi',
      render: (member) => formatDateTime(member.created_at),
    },
    {
      key: 'status',
      header: 'Durum',
      render: (member) => {
        const state = member.is_active ? 'true' : 'false'
        return <Badge tone={userActiveTone[state]}>{userActiveLabel[state]}</Badge>
      },
    },
    {
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (member) =>
        member.is_active ? (
          <Button
            variant="ghost"
            aria-label={`${member.full_name}: erişim QR'ı`}
            onClick={() => setPassFor(member)}
          >
            Erişim QR'ı
          </Button>
        ) : null,
    },
  ]
  const members = useQuery({
    queryKey: memberKeys.list(filter.q, filter.page),
    queryFn: ({ signal }) => membersApi.list(filter.q, filter.page, signal),
    placeholderData: keepPreviousData,
  })

  let body
  if (members.isPending) {
    body = <Skeleton lines={6} label="Üyeler yükleniyor" />
  } else if (members.isError) {
    body = (
      <ErrorState onRetry={() => void members.refetch()}>
        {members.error instanceof ApiError ? members.error.message : undefined}
      </ErrorState>
    )
  } else if (members.data.items.length === 0 && filter.q) {
    body = (
      <NoResults
        query={filter.q}
        noun="üye"
        onClear={() => {
          setFilter({ q: '', page: 1 })
          setSearchKey((key) => key + 1)
        }}
      />
    )
  } else if (members.data.items.length === 0) {
    body = (
      <EmptyState icon={<UsersIcon />} title="Henüz üye yok">
        Üyeler giriş sayfasından kayıt olabilir veya "Yeni Üye" ile hesap açabilirsiniz.
      </EmptyState>
    )
  } else {
    body = (
      <div aria-busy={members.isFetching || undefined} className={styles.results}>
        <Table
          columns={columns}
          rows={members.data.items}
          rowKey={(member) => member.user_id}
          caption="Üye listesi"
        />
        <Pagination
          total={members.data.total}
          page={members.data.page}
          pageSize={PAGE_SIZE}
          ofNoun="üyeden"
          onPageChange={(page) => setFilter((current) => ({ ...current, page }))}
        />
      </div>
    )
  }

  return (
    <Page
      title="Üyeler"
      breadcrumb={[{ label: 'Üyeler' }]}
      actions={
        <Button icon={<PlusIcon />} onClick={() => setAdding(true)}>
          Yeni Üye
        </Button>
      }
    >
      <Card>
        <Toolbar>
          <SearchInput
            key={searchKey}
            label="Üye ara"
            placeholder="Ad soyad veya e-posta ara"
            onSearch={(q) => setFilter({ q, page: 1 })}
          />
        </Toolbar>
        {body}
      </Card>
      {adding ? <MemberFormModal onClose={() => setAdding(false)} /> : null}
      {passFor ? <AccessPassModal member={passFor} onClose={() => setPassFor(null)} /> : null}
    </Page>
  )
}
