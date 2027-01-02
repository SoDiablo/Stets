/**
 * Kişi Detayı — the assignment history of one person (FR-22).
 *
 * UI-6 / F5: the page follows the Card/Table/Badge style of the other screens: a header card
 * (name, type badge, team, phone, status badge), three stat boxes (Açık, Gecikmiş, Toplam), the
 * assignments as a table and the returns as a clean expandable row.
 */
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatDate, formatNumber, formatPhone } from '../../shared/format'
import { personTypeLabel } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Card, StatCard } from '../../shared/ui/Card'
import { PackageIcon, UserCheckIcon, WarningIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { CellText, Table, type Column } from '../../shared/ui/Table'
import { assignmentsApi, type Assignment, type AssignmentReturn, type Person } from './api'
import styles from './AssignmentsPage.module.css'

/** UI-6 / F5: the state of an assignment in the table. */
function statusLabel(assignment: Assignment): string {
  if (assignment.is_overdue) return 'Gecikmiş'
  if (assignment.status === 'KAPANDI') return 'Kapandı'
  return 'Açık'
}

function statusTone(assignment: Assignment): 'danger' | 'success' | 'neutral' {
  if (assignment.is_overdue) return 'danger'
  if (assignment.status === 'KAPANDI') return 'neutral'
  return 'success'
}

/** UI-6 / F5: the initials in the avatar of the header card ("Can Kaya" -> "CK"). */
function initials(fullName: string): string {
  const parts = fullName.trim().split(/\s+/).filter(Boolean)
  const letters = parts.length > 1 ? [parts[0], parts[parts.length - 1]] : parts
  return letters.map((part) => part.charAt(0).toLocaleUpperCase('tr-TR')).join('') || '?'
}

/** UI-6 / F5: the state of a return in the expandable row. */
const RETURN_CONDITION_LABELS: Record<string, string> = {
  SAGLAM: 'Sağlam',
  HASARLI: 'Hasarlı',
  KAYIP: 'Kayıp',
}

const RETURN_CONDITION_TONES: Record<string, 'success' | 'warning' | 'danger'> = {
  SAGLAM: 'success',
  HASARLI: 'warning',
  KAYIP: 'danger',
}

export function PersonDetailPage() {
  const { id } = useParams()
  const [person, setPerson] = useState<Person | null>(null)
  const [assignments, setAssignments] = useState<Assignment[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!id) return
    void assignmentsApi
      .getPersonAssignments(Number(id))
      .then((result) => {
        setPerson(result.person)
        setAssignments(result.assignments)
        setError(null)
      })
      .catch((reason) => {
        setError(reason instanceof ApiError ? reason.message : 'Kişi bilgileri yüklenemedi.')
      })
      .finally(() => setLoading(false))
  }, [id])

  if (loading)
    return (
      <Page title="Kişi Detayı">
        <Skeleton lines={5} label="Kişi yükleniyor" />
      </Page>
    )
  if (error)
    return (
      <Page title="Kişi Detayı">
        <ErrorState onRetry={() => window.location.reload()}>{error}</ErrorState>
      </Page>
    )
  if (!person)
    return (
      <Page title="Kişi Detayı">
        <EmptyState title="Kişi bulunamadı" level={3}>
          Aradığınız kişi sistemde kayıtlı değil.
        </EmptyState>
      </Page>
    )

  const openCount = assignments.filter((item) => item.status !== 'KAPANDI').length
  const overdueCount = assignments.filter((item) => item.is_overdue).length

  const columns: Column<Assignment>[] = [
    {
      key: 'equipment',
      header: 'Ekipman',
      render: (assignment) => (
        <CellText
          main={assignment.equipment.name}
          sub={assignment.equipment.serial_no ?? undefined}
        />
      ),
    },
    {
      key: 'quantity',
      header: 'Adet',
      align: 'num',
      render: (assignment) => formatNumber(assignment.quantity),
    },
    {
      key: 'returned',
      header: 'İade edilen',
      align: 'num',
      render: (assignment) => formatNumber(assignment.returned_qty),
    },
    {
      key: 'issued_by',
      header: 'Veren',
      render: ({ issued_by }) => (
        <CellText
          main={issued_by.full_name}
          sub={<span className={styles.phone}>{issued_by.phone ?? 'Telefon kayıtlı değil'}</span>}
        />
      ),
    },
    {
      key: 'issue_date',
      header: 'Veriliş',
      render: (assignment) => formatDate(assignment.issue_date),
    },
    {
      key: 'due_date',
      header: 'Son tarih',
      render: (assignment) => formatDate(assignment.due_date),
    },
    {
      key: 'status',
      header: 'Durum',
      render: (assignment) => (
        <Badge tone={statusTone(assignment)}>{statusLabel(assignment)}</Badge>
      ),
    },
    {
      key: 'returns',
      header: 'İadeler',
      render: (assignment) => <ReturnsCell returns={assignment.returns ?? []} />,
    },
  ]

  return (
    <Page
      title="Kişi Detayı"
      breadcrumb={[{ label: 'Zimmet / İade' }, { label: 'Kişiler' }, { label: person.full_name }]}
      wide
    >
      <Link to="/zimmet" className={styles.backLink}>
        ← Geri
      </Link>

      {/* UI-6 / F5: the header card (avatar, name, badges, labelled details). */}
      <Card padded>
        <div className={styles.personHeader}>
          <span className={styles.avatar} aria-hidden="true">
            {initials(person.full_name)}
          </span>
          <div className={styles.personMain}>
            <div className={styles.personTitleRow}>
              <h2 className={styles.personName}>{person.full_name}</h2>
              <Badge tone={person.person_type === 'SPORCU' ? 'info' : 'neutral'}>
                {personTypeLabel[person.person_type]}
              </Badge>
              <Badge tone={person.is_active ? 'success' : 'neutral'}>
                {person.is_active ? 'Aktif' : 'Pasif'}
              </Badge>
            </div>
            <dl className={styles.personDetails}>
              <div className={styles.personDetail}>
                <dt>Takım / Birim</dt>
                <dd>{person.team_unit ?? 'Belirtilmemiş'}</dd>
              </div>
              <div className={styles.personDetail}>
                <dt>Telefon</dt>
                <dd>{person.phone ? formatPhone(person.phone) : 'Belirtilmemiş'}</dd>
              </div>
            </dl>
          </div>
        </div>
      </Card>

      {/* UI-6 / F5: the three stat boxes. */}
      <div className={styles.statRow}>
        <StatCard
          label="Açık"
          value={openCount}
          subtitle="kişide bulunan ekipman"
          icon={<PackageIcon />}
          tone="info"
        />
        <StatCard
          label="Gecikmiş"
          value={overdueCount}
          subtitle="iade tarihi geçti"
          icon={<WarningIcon />}
          tone="warning"
        />
        <StatCard
          label="Toplam"
          value={assignments.length}
          subtitle="zimmet kaydı"
          icon={<UserCheckIcon />}
          tone="neutral"
        />
      </div>

      <Card title="Zimmet geçmişi" padded>
        {assignments.length === 0 ? (
          <EmptyState title="Bu kişiye ait zimmet kaydı yok." level={3}>
            Kişiye zimmet verildiğinde kayıtlar burada listelenir.
          </EmptyState>
        ) : (
          <Table
            columns={columns}
            rows={assignments}
            rowKey={(assignment) => assignment.assignment_id}
            caption="Kişinin zimmet geçmişi"
          />
        )}
      </Card>
    </Page>
  )
}

/** UI-6 / F5: the returns as a clean expandable row (date, quantity, badge, fault link). */
function ReturnsCell({ returns }: { returns: AssignmentReturn[] }) {
  if (returns.length === 0) return <span className={styles.muted}>—</span>
  return (
    <details className={styles.returns}>
      <summary>{returns.length} kayıt</summary>
      <ul className={styles.returnsList}>
        {returns.map((item) => (
          <li key={item.return_id} className={styles.returnsItem}>
            <span className={styles.returnsDate}>{formatDate(item.return_date)}</span>
            <span className={styles.returnsQty}>{formatNumber(item.quantity)} adet</span>
            <Badge tone={RETURN_CONDITION_TONES[item.return_condition] ?? 'neutral'}>
              {RETURN_CONDITION_LABELS[item.return_condition] ?? item.return_condition}
            </Badge>
            {item.fault_id != null ? (
              <Link className={styles.link} to={`/arizalar/${item.fault_id}`}>
                Arıza #{item.fault_id}
              </Link>
            ) : null}
          </li>
        ))}
      </ul>
    </details>
  )
}
