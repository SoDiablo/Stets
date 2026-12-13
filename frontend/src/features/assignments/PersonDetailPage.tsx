import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatDate } from '../../shared/format'
import { Badge } from '../../shared/ui/Badge'
import { Card } from '../../shared/ui/Card'
import { Page } from '../../shared/ui/Page'
import { assignmentsApi, type Assignment, type Person } from './api'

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
        <p role="status">Yükleniyor…</p>
      </Page>
    )
  if (error)
    return (
      <Page title="Kişi Detayı">
        <p role="alert">{error}</p>
      </Page>
    )
  if (!person)
    return (
      <Page title="Kişi Detayı">
        <p role="alert">Kişi bulunamadı.</p>
      </Page>
    )

  const openCount = assignments.filter((item) => item.status !== 'KAPANDI').length
  const overdueCount = assignments.filter((item) => item.is_overdue).length

  return (
    <Page
      title="Kişi Detayı"
      breadcrumb={[{ label: 'Zimmet / İade' }, { label: 'Kişiler' }, { label: person.full_name }]}
      wide
    >
      <p>
        <Link to="/zimmet">← Geri</Link>
      </p>
      <Card>
        <h2>{person.full_name}</h2>
        <p>
          {person.person_type === 'PERSONEL' ? 'Personel' : 'Sporcu'} ·{' '}
          {person.team_unit ?? 'Birim belirtilmemiş'} · {person.phone ?? 'Telefon belirtilmemiş'}{' '}
          <Badge tone={person.is_active ? 'success' : 'neutral'}>
            {person.is_active ? 'Aktif' : 'Pasif'}
          </Badge>
        </p>
        <p>
          Açık zimmet: {openCount} · Gecikmiş: {overdueCount} · Toplam: {assignments.length}
        </p>
      </Card>
      {assignments.length === 0 ? (
        <p role="status">Bu kişiye ait zimmet kaydı yok.</p>
      ) : (
        <Card>
          <table>
            <caption className="visually-hidden">Kişinin zimmet geçmişi</caption>
            <thead>
              <tr>
                <th>Ekipman</th>
                <th>Adet</th>
                <th>İade edilen</th>
                <th>Veriliş</th>
                <th>Son tarih</th>
                <th>Durum</th>
                <th>İadeler</th>
              </tr>
            </thead>
            <tbody>
              {assignments.map((assignment) => (
                <tr key={assignment.assignment_id}>
                  <td>{assignment.equipment.name}</td>
                  <td>{assignment.quantity}</td>
                  <td>{assignment.returned_qty}</td>
                  <td>{formatDate(assignment.issue_date)}</td>
                  <td>{formatDate(assignment.due_date)}</td>
                  <td>
                    <Badge tone={statusTone(assignment)}>{statusLabel(assignment)}</Badge>
                  </td>
                  <td>
                    <details>
                      <summary>{assignment.returns?.length ?? 0} kayıt</summary>
                      <ul>
                        {(assignment.returns ?? []).map((item) => (
                          <li key={item.return_id}>
                            {item.quantity} · {item.return_condition} ·{' '}
                            {formatDate(item.return_date)}
                          </li>
                        ))}
                      </ul>
                    </details>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </Page>
  )
}
