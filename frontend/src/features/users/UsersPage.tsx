/**
 * Kullanıcı Yönetimi — screen 9.8, route /kullanicilar (FR-04, BR-16, BR-17).
 * Owner: Kusai (SoDiablo). M2-KUS-01; the Denetim Kayıtları tab follows in M2-KUS-03.
 *
 * The switch makes a user passive or active again (BR-16, D-14); "Sil" is only for an account that
 * was never used (#178). A Yönetici cannot
 * make their own account passive or change their own role (team policy D-29).
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { useAuth } from '../../shared/hooks/useAuth'
import { roleLabel, userActiveLabel, userActiveTone, type RoleName } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button, IconButton } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Checkbox, Select, Switch } from '../../shared/ui/Field'
import { EditIcon, PlusIcon, UsersIcon } from '../../shared/ui/icons'
import { ConfirmDialog } from '../../shared/ui/Modal'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { useToast } from '../../shared/ui/toast-context'
import { SearchInput, Toolbar } from '../../shared/ui/Toolbar'
import { PAGE_SIZE, userKeys, usersApi, type User, type UserFilters } from './api'
import { useDeletable } from '../records/deletable'
import { DeleteRecord } from '../records/DeleteRecord'
import { UserFormModal } from './UserFormModal'
import styles from './UsersPage.module.css'

const NO_FILTERS: UserFilters = { q: '', role: '', passive: false, page: 1 }
const ROLE_ORDER: readonly RoleName[] = ['YONETICI', 'DEPO_SORUMLUSU', 'TEKNIK_PERSONEL', 'UYE']

type FormTarget = { mode: 'create' } | { mode: 'edit'; user: User }

export function UsersPage() {
  const { user: me } = useAuth()
  const toast = useToast()
  const queryClient = useQueryClient()

  const [filters, setFilters] = useState<UserFilters>(NO_FILTERS)
  // Changing the key clears the search box when "Filtreleri Temizle" is used.
  const [searchKey, setSearchKey] = useState(0)
  const [formTarget, setFormTarget] = useState<FormTarget | null>(null)
  const [toDeactivate, setToDeactivate] = useState<User | null>(null)

  const roles = useQuery({
    queryKey: userKeys.roles,
    queryFn: ({ signal }) => usersApi.roles(signal),
    staleTime: Number.POSITIVE_INFINITY,
  })
  const users = useQuery({
    queryKey: userKeys.list(filters),
    queryFn: ({ signal }) => usersApi.list(filters, signal),
    placeholderData: keepPreviousData,
  })

  const deletable = useDeletable(
    'users',
    users.data?.items.map((user) => user.user_id),
  )

  const setStatus = useMutation({
    mutationFn: ({ user, active }: { user: User; active: boolean }) =>
      usersApi.setStatus(user.user_id, active),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: userKeys.all })
      toast.show(
        saved.is_active
          ? `${saved.full_name} aktifleştirildi; tekrar giriş yapabilir.`
          : `${saved.full_name} pasife alındı; artık giriş yapamaz.`,
      )
      setToDeactivate(null)
    },
    onError: (error) => {
      toast.show(
        error instanceof ApiError ? error.message : 'Durum değiştirilemedi. Tekrar deneyin.',
        'error',
      )
      setToDeactivate(null)
    },
  })

  const filtersActive = filters.q !== '' || filters.role !== ''
  const update = (change: Partial<UserFilters>) =>
    setFilters((current) => ({ ...current, page: 1, ...change }))
  const clearFilters = () => {
    setFilters(NO_FILTERS)
    setSearchKey((key) => key + 1)
  }

  const columns: Column<User>[] = [
    {
      key: 'name',
      header: 'Ad Soyad',
      render: (user) => (
        <CellText
          main={user.full_name}
          sub={user.user_id === me?.user_id ? 'Sizin hesabınız' : undefined}
        />
      ),
    },
    { key: 'email', header: 'E-posta', render: (user) => (user.anonymized_at ? '—' : user.email) },
    {
      key: 'role',
      header: 'Rol',
      render: (user) => roleLabel[user.role.role_name] ?? user.role.role_name,
    },
    {
      key: 'status',
      header: 'Durum',
      render: (user) => {
        const self = user.user_id === me?.user_id
        const state = user.is_active ? 'true' : 'false'
        return (
          <span className={styles.status}>
            <Badge tone={userActiveTone[state]}>{userActiveLabel[state]}</Badge>
            <span title={self ? 'Kendi hesabınızı pasife alamazsınız.' : undefined}>
              <Switch
                checked={user.is_active}
                label={`${user.full_name}: hesap durumu`}
                disabled={self || !!user.anonymized_at || setStatus.isPending}
                onChange={(active) => {
                  if (active) setStatus.mutate({ user, active: true })
                  else setToDeactivate(user)
                }}
              />
            </span>
          </span>
        )
      },
    },
    {
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (user) => (
        <>
          <DeleteRecord
            kind="users"
            id={user.user_id}
            name={user.full_name}
            listKey={userKeys.all}
            deletable={deletable}
            onPassive={user.is_active ? () => setToDeactivate(user) : undefined}
          />
          {user.anonymized_at ? null : (
            <IconButton
              label={`${user.full_name}: düzenle`}
              onClick={() => setFormTarget({ mode: 'edit', user })}
            >
              <EditIcon />
            </IconButton>
          )}
        </>
      ),
    },
  ]

  const data = users.data
  let body
  if (users.isPending) {
    body = <Skeleton lines={6} label="Kullanıcılar yükleniyor" />
  } else if (users.isError) {
    body = (
      <ErrorState onRetry={() => void users.refetch()}>
        {users.error instanceof ApiError ? users.error.message : undefined}
      </ErrorState>
    )
  } else if (data && data.items.length === 0 && filtersActive) {
    body = <NoResults query={filters.q || undefined} noun="kullanıcı" onClear={clearFilters} />
  } else if (data && data.items.length === 0) {
    body = (
      <EmptyState icon={<UsersIcon />} title="Henüz kullanıcı yok">
        İlk kullanıcıyı "Yeni Kullanıcı" ile ekleyin.
      </EmptyState>
    )
  } else if (data) {
    body = (
      <div aria-busy={users.isFetching || undefined} className={styles.results}>
        <Table
          columns={columns}
          rows={data.items}
          rowKey={(user) => user.user_id}
          caption="Kullanıcı listesi"
        />
        <Pagination
          total={data.total}
          page={data.page}
          pageSize={PAGE_SIZE}
          ofNoun="kullanıcıdan"
          onPageChange={(page) => setFilters((current) => ({ ...current, page }))}
        />
      </div>
    )
  }

  const roleOptions = roles.data ?? []

  return (
    <Page
      title="Kullanıcı Yönetimi"
      breadcrumb={[{ label: 'Kullanıcı Yönetimi' }]}
      actions={
        <Button
          icon={<PlusIcon />}
          disabled={!roles.data}
          onClick={() => setFormTarget({ mode: 'create' })}
        >
          Yeni Kullanıcı
        </Button>
      }
    >
      <Card>
        <Toolbar>
          <SearchInput
            key={searchKey}
            label="Kullanıcı ara"
            placeholder="Ad soyad, telefon veya e-posta ara"
            onSearch={(q) => update({ q })}
          />
          <Select
            aria-label="Rol"
            name="role"
            value={filters.role}
            onChange={(event) => update({ role: event.target.value as RoleName | '' })}
          >
            <option value="">Tüm Roller</option>
            {ROLE_ORDER.map((role) => (
              <option key={role} value={role}>
                {roleLabel[role]}
              </option>
            ))}
          </Select>
          <Checkbox
            label="Pasifleri göster"
            checked={filters.passive}
            onChange={(event) => update({ passive: event.target.checked })}
          />
        </Toolbar>
        {body}
      </Card>

      {formTarget ? (
        <UserFormModal
          key={formTarget.mode === 'edit' ? formTarget.user.user_id : 'new'}
          mode={formTarget.mode}
          user={formTarget.mode === 'edit' ? formTarget.user : undefined}
          roles={roleOptions}
          isSelf={formTarget.mode === 'edit' && formTarget.user.user_id === me?.user_id}
          onClose={() => setFormTarget(null)}
        />
      ) : null}

      <ConfirmDialog
        open={toDeactivate !== null}
        title="Kullanıcı pasife alınsın mı?"
        confirmLabel="Pasife Al"
        busy={setStatus.isPending}
        onConfirm={() => toDeactivate && setStatus.mutate({ user: toDeactivate, active: false })}
        onCancel={() => setToDeactivate(null)}
      >
        {toDeactivate?.full_name} sisteme giriş yapamaz ve açık oturumu bir sonraki işlemde kapanır.
        Kayıtları silinmez; hesabı istediğiniz zaman yeniden aktifleştirebilirsiniz.
      </ConfirmDialog>
    </Page>
  )
}
