/** Üyeler — /uyeler (P3-K1). Yönetici and Teknik Personel list and open member accounts. */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import { userActiveLabel, userActiveTone } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Checkbox } from '../../shared/ui/Field'
import { PlusIcon, UsersIcon } from '../../shared/ui/icons'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { useToast } from '../../shared/ui/toast-context'
import { SearchInput, Toolbar } from '../../shared/ui/Toolbar'
import { AccessPassModal } from '../access/AccessPassModal'
import { accessApi, accessKeys, type InsideMember } from '../access/api'
import { useDeletable } from '../records/deletable'
import { DeleteRecord } from '../records/DeleteRecord'
import { HistoryTimeline } from '../subscriptions/HistoryTimeline'
import { NewSubscription } from '../subscriptions/NewSubscription'
import styles from '../users/UsersPage.module.css'
import { memberKeys, membersApi, PAGE_SIZE, photoPath, type Member } from './api'
import { MemberEditModal } from './MemberEditModal'
import { MemberFormModal } from './MemberFormModal'
import { MemberPhoto } from './MemberPhoto'
import photoStyles from './MemberPhoto.module.css'

export function MembersPage() {
  const [filter, setFilter] = useState({ q: '', page: 1, passive: false })
  // Changing the key clears the search box when "Filtreleri Temizle" is used.
  const [searchKey, setSearchKey] = useState(0)
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<Member | null>(null)
  // A new member usually buys a subscription: the form follows, and can be closed.
  const [selling, setSelling] = useState<Member | null>(null)
  const [historyOf, setHistoryOf] = useState<Member | null>(null)
  const [passFor, setPassFor] = useState<Member | null>(null)
  const [leaving, setLeaving] = useState<Member | null>(null)
  const inside = useQuery({
    queryKey: accessKeys.inside,
    queryFn: ({ signal }) => accessApi.inside(signal),
  })
  const members = useQuery({
    queryKey: memberKeys.list(filter.q, filter.page, filter.passive),
    queryFn: ({ signal }) => membersApi.list(filter.q, filter.page, filter.passive, signal),
    placeholderData: keepPreviousData,
  })
  const deletable = useDeletable(
    'users',
    members.data?.items.map((member) => member.user_id),
  )
  const entryOf = (member: Member) => inside.data?.find((entry) => entry.user_id === member.user_id)
  const columns: Column<Member>[] = [
    {
      key: 'name',
      header: 'Ad Soyad',
      render: (member) => {
        const entry = entryOf(member)
        return entry ? (
          <span className={photoStyles.withName}>
            <MemberPhoto path={photoPath(member.user_id)} name={member.full_name} />
            <CellText main={member.full_name} sub={`İçeride: ${entry.facility_name}`} />
          </span>
        ) : (
          member.full_name
        )
      },
    },
    {
      key: 'email',
      header: 'E-posta',
      render: (member) => (member.anonymized_at ? '—' : member.email),
    },
    {
      key: 'phone',
      header: 'Telefon',
      render: (member) => (member.anonymized_at ? '—' : (member.phone ?? 'Telefon eksik')),
    },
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
      render: (member) => (
        <>
          {member.anonymized_at ? null : (
            <Button
              variant="ghost"
              aria-label={`${member.full_name}: düzenle`}
              onClick={() => setEditing(member)}
            >
              Düzenle
            </Button>
          )}
          <Button
            variant="ghost"
            aria-label={`${member.full_name}: geçmiş`}
            onClick={() => setHistoryOf(member)}
          >
            Geçmiş
          </Button>
          {entryOf(member) ? (
            <Button
              variant="ghost"
              aria-label={`${member.full_name}: çıkış yap`}
              onClick={() => setLeaving(member)}
            >
              Çıkış Yap
            </Button>
          ) : null}
          {member.is_active ? (
            <Button
              variant="ghost"
              aria-label={`${member.full_name}: erişim QR'ı`}
              onClick={() => setPassFor(member)}
            >
              Erişim QR'ı
            </Button>
          ) : null}
          <DeleteRecord
            kind="users"
            id={member.user_id}
            name={member.full_name}
            listKey={memberKeys.all}
            deletable={deletable}
          />
        </>
      ),
    },
  ]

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
          setFilter({ q: '', page: 1, passive: false })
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
            placeholder="Ad soyad, telefon veya e-posta ara"
            onSearch={(q) => setFilter((current) => ({ ...current, q, page: 1 }))}
          />
          <Checkbox
            label="Pasifleri göster"
            checked={filter.passive}
            onChange={(event) =>
              setFilter((current) => ({ ...current, page: 1, passive: event.target.checked }))
            }
          />
        </Toolbar>
        {inside.isError ? (
          <InlineAlert tone="warning" title="İçerideki üyeler gösterilemiyor. ">
            Sayfayı yenileyip tekrar deneyin.
          </InlineAlert>
        ) : null}
        {body}
      </Card>
      {adding ? <MemberFormModal onClose={() => setAdding(false)} onCreated={setSelling} /> : null}
      {selling ? <NewSubscription member={selling} onClose={() => setSelling(null)} /> : null}
      {historyOf ? (
        <Modal
          open
          wide
          onClose={() => setHistoryOf(null)}
          title={`Geçmiş: ${historyOf.full_name}`}
          footer={
            <Button variant="secondary" onClick={() => setHistoryOf(null)}>
              Kapat
            </Button>
          }
        >
          <HistoryTimeline scope={{ member_user_id: historyOf.user_id }} />
        </Modal>
      ) : null}
      {editing ? <MemberEditModal member={editing} onClose={() => setEditing(null)} /> : null}
      {passFor ? <AccessPassModal member={passFor} onClose={() => setPassFor(null)} /> : null}
      {leaving ? (
        <ExitDialog member={leaving} entry={entryOf(leaving)} onClose={() => setLeaving(null)} />
      ) : null}
    </Page>
  )
}

/** P3-H4: the exit of a member who left without scanning the gate. */
function ExitDialog({
  member,
  entry,
  onClose,
}: {
  member: Member
  entry?: InsideMember
  onClose: () => void
}) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const exit = useMutation({
    mutationFn: () => accessApi.staffExit(member.user_id),
    onSuccess: () => {
      toast.show(`Çıkış yapıldı: ${member.full_name}.`)
      onClose()
    },
    onSettled: () => void queryClient.invalidateQueries({ queryKey: accessKeys.inside }),
  })
  return (
    <Modal
      open
      onClose={exit.isPending ? () => undefined : onClose}
      title="Üyenin çıkışı yapılsın mı?"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={exit.isPending}>
            Vazgeç
          </Button>
          <Button onClick={() => exit.mutate()} busy={exit.isPending} busyText="Kaydediliyor…">
            Çıkış Yap
          </Button>
        </>
      }
    >
      {exit.error ? (
        <InlineAlert tone="danger" title="Çıkış yapılamadı. ">
          {exit.error instanceof ApiError ? exit.error.message : 'Beklenmeyen bir hata oluştu.'}
        </InlineAlert>
      ) : null}
      <p>
        {member.full_name}
        {entry ? `, ${entry.facility_name} alanına ${formatDateTime(entry.entered_at)} girdi` : ''}.
        Yalnızca üye alandan ayrıldıysa onaylayın.
      </p>
    </Modal>
  )
}
