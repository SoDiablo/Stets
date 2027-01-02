/** The chosen person in the Zimmet Ver form: who it is, and why a zimmet would be refused. */
import { formatPhone } from '../../shared/format'
import { personTypeLabel } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { RecordCard } from '../../shared/ui/RecordCard'
import type { Person } from './api'

export interface PersonCardProps {
  person: Person
  /** Undefined until it is loaded. */
  openCount: number | undefined
  isOverdue: boolean
  isManager: boolean
  onEdit?: () => void
}

export function PersonCard({ person, openCount, isOverdue, isManager, onEdit }: PersonCardProps) {
  return (
    <RecordCard
      label="Seçilen kişi"
      title={person.full_name}
      badges={
        <>
          <Badge tone="info">{personTypeLabel[person.person_type]}</Badge>
          {person.is_active ? null : <Badge tone="neutral">Pasif</Badge>}
        </>
      }
      details={[
        { label: 'Telefon', value: person.phone ? formatPhone(person.phone) : '—' },
        { label: 'Birim / Takım', value: person.team_unit ?? '—' },
        { label: 'Açık zimmet', value: openCount ?? '…' },
      ]}
      onEdit={onEdit}
      editLabel="Kişi bilgilerini düzenle"
    >
      {person.is_active ? null : (
        <InlineAlert tone="warning">Pasif kişiye zimmet verilemez.</InlineAlert>
      )}
      {person.phone ? null : (
        <InlineAlert tone="warning">
          Telefon numarası kayıtlı değil. Numara eklenmeden zimmet verilemez.
        </InlineAlert>
      )}
      {isOverdue && person.has_open_assignment_exception ? (
        <InlineAlert tone="info">
          {isManager
            ? 'Gecikmiş zimmeti var, istisna tanındı: tek bir zimmet verebilirsiniz.'
            : 'Gecikmiş zimmeti var. İstisna tanındı; zimmeti Yönetici verebilir.'}
        </InlineAlert>
      ) : null}
      {isOverdue && !person.has_open_assignment_exception ? (
        <InlineAlert tone="danger" rule="BR-09">
          Bu kişinin gecikmiş zimmeti var. Yeni zimmet için Yönetici istisnası gerekir.
        </InlineAlert>
      ) : null}
    </RecordCard>
  )
}
