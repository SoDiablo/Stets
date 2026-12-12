/**
 * Zimmet / İade — screen 9.4, route /zimmet.
 * Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01 … M2-HUS-06.
 * Replace the placeholder with the real screen; keep <Page> from shared/ui for the title.
 */
import { useCallback, useEffect, useState, type ChangeEvent, type KeyboardEvent } from 'react'
import { ApiError } from '../../shared/api/client'
import { assignmentsApi, personsApi } from './api'
import type { Person, PersonType } from './api'
import { Page } from '../../shared/ui/Page'
import { Button } from '../../shared/ui/Button'
import { Input, Select } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { useToast } from '../../shared/ui/toast-context'
import { usePermission } from '../../shared/hooks/useAuth'

export function AssignmentsPage() {
  const toast = useToast()
  const { hasRole } = usePermission()
  const canWrite = hasRole('DEPO_SORUMLUSU')
  const [people, setPeople] = useState<Person[]>([])
  const [name, setName] = useState('')
  const [type, setType] = useState<PersonType>('PERSONEL')
  const [team, setTeam] = useState('')
  const [q, setQ] = useState('')
  const [assignments, setAssignments] = useState<
    Awaited<ReturnType<typeof assignmentsApi.list>>['items']
  >([])
  const [equipment, setEquipment] = useState<
    Awaited<ReturnType<typeof assignmentsApi.equipment>>['items']
  >([])
  const [personId, setPersonId] = useState('')
  const [equipmentId, setEquipmentId] = useState('')
  const [quantity, setQuantity] = useState(1)
  const [dueDate, setDueDate] = useState(() =>
    new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10),
  )
  const [returnId, setReturnId] = useState<number | null>(null)
  const [returnQty, setReturnQty] = useState(1)
  const [returnCondition, setReturnCondition] = useState<'SAGLAM' | 'HASARLI' | 'KAYIP'>('SAGLAM')
  const [faultDescription, setFaultDescription] = useState('')
  const [formError, setFormError] = useState<ApiError | null>(null)
  const [returnError, setReturnError] = useState<ApiError | null>(null)
  const load = useCallback(
    () =>
      personsApi
        .list({ q: q || undefined, page: 1, page_size: 20 })
        .then((r) => setPeople(r.items))
        .catch(() => undefined),
    [q],
  )
  useEffect(() => {
    void load()
  }, [load])
  useEffect(() => {
    void assignmentsApi
      .list()
      .then((r) => setAssignments(r.items))
      .catch(() => undefined)
    void assignmentsApi
      .equipment()
      .then((r) => setEquipment(r.items))
      .catch(() => undefined)
  }, [])
  const create = async () => {
    if (!name.trim()) return
    setFormError(null)
    try {
      await personsApi.create({
        full_name: name.trim(),
        person_type: type,
        team_unit: team || undefined,
      })
      setName('')
      setTeam('')
      await load()
      toast.show('Kişi oluşturuldu.')
    } catch (error) {
      if (error instanceof ApiError) setFormError(error)
      else toast.show('Kişi oluşturulamadı.', 'error')
    }
  }
  const change = (setter: (value: string) => void) => (e: ChangeEvent<HTMLInputElement>) =>
    setter(e.target.value)
  const key = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') void load()
  }
  const createAssignment = async () => {
    if (!personId || !equipmentId) return
    setReturnError(null)
    try {
      await assignmentsApi.create({
        person_id: Number(personId),
        equipment_id: Number(equipmentId),
        quantity,
        due_date: dueDate,
      })
      setAssignments((await assignmentsApi.list()).items)
      toast.show('Zimmet verildi.')
    } catch (error) {
      if (error instanceof ApiError) setReturnError(error)
      else toast.show('Zimmet verilemedi.', 'error')
    }
  }
  const receiveReturn = async () => {
    if (returnId === null) return
    setReturnError(null)
    try {
      await assignmentsApi.return(returnId, {
        quantity: returnQty,
        return_condition: returnCondition,
        fault_description: returnCondition === 'HASARLI' ? faultDescription : undefined,
      })
      setAssignments((await assignmentsApi.list()).items)
      setReturnId(null)
      setFaultDescription('')
      toast.show('İade kaydedildi.')
    } catch (error) {
      if (error instanceof ApiError) setReturnError(error)
      else toast.show('İade kaydedilemedi.', 'error')
    }
  }
  return (
    <Page
      title="Zimmet / İade"
      breadcrumb={[{ label: 'Zimmet / İade' }, { label: 'Kişiler' }]}
      wide
    >
      <section aria-labelledby="persons-title">
        {formError ? (
          <InlineAlert tone="danger" title="Kişi oluşturulamadı" rule={formError.rule}>
            {formError.message}
          </InlineAlert>
        ) : null}
        <h2 id="persons-title">Kişiler</h2>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <Input
            aria-label="Kişi ara"
            placeholder="Kişi ara"
            value={q}
            onChange={change(setQ)}
            onKeyDown={key}
          />
          <Input
            aria-label="Ad soyad"
            placeholder="Ad Soyad"
            value={name}
            onChange={change(setName)}
          />
          <Select
            aria-label="Kişi türü"
            value={type}
            onChange={(e) => setType(e.target.value as PersonType)}
          >
            <option value="PERSONEL">Personel</option>
            <option value="SPORCU">Sporcu</option>
          </Select>
          <Input
            aria-label="Birim veya takım"
            placeholder="Birim / Takım"
            value={team}
            onChange={change(setTeam)}
          />
          {canWrite ? <Button onClick={() => void create()}>Kişi Ekle</Button> : null}
        </div>
        <table>
          <thead>
            <tr>
              <th>Ad Soyad</th>
              <th>Tür</th>
              <th>Birim / Takım</th>
              <th>Durum</th>
              <th>İşlem</th>
            </tr>
          </thead>
          <tbody>
            {people.map((person) => (
              <tr key={person.person_id}>
                <td>{person.full_name}</td>
                <td>{person.person_type === 'PERSONEL' ? 'Personel' : 'Sporcu'}</td>
                <td>{person.team_unit ?? '—'}</td>
                <td>{person.is_active ? 'Aktif' : 'Pasif'}</td>
                <td>
                  {canWrite ? (
                    <Button
                      variant="ghost"
                      onClick={() =>
                        void personsApi.status(person.person_id, !person.is_active).then(load)
                      }
                    >
                      {person.is_active ? 'Pasife Al' : 'Aktifleştir'}
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section aria-labelledby="assign-title">
        {returnError ? (
          <InlineAlert tone="danger" title="İşlem başarısız" rule={returnError.rule}>
            {returnError.message}
          </InlineAlert>
        ) : null}
        <h2 id="assign-title">Zimmet Ver</h2>
        <Select
          aria-label="Kişi seçin"
          value={personId}
          onChange={(e) => setPersonId(e.target.value)}
        >
          <option value="">Kişi seçin</option>
          {people
            .filter((person) => person.is_active)
            .map((person) => (
              <option key={person.person_id} value={person.person_id}>
                {person.full_name}
              </option>
            ))}
        </Select>
        <Select
          aria-label="Ekipman seçin"
          value={equipmentId}
          onChange={(e) => setEquipmentId(e.target.value)}
        >
          <option value="">Ekipman seçin</option>
          {equipment.map((item) => (
            <option key={item.equipment_id} value={item.equipment_id}>
              {item.name} · Kullanılabilir: {item.stock_qty}
            </option>
          ))}
        </Select>
        <Input
          aria-label="Miktar"
          type="number"
          min={1}
          value={quantity}
          onChange={(e) => setQuantity(Number(e.target.value))}
        />
        <Input
          aria-label="Teslim tarihi"
          type="date"
          value={dueDate}
          onChange={(e) => setDueDate(e.target.value)}
        />
        {canWrite ? <Button onClick={() => void createAssignment()}>Zimmet Ver</Button> : null}
      </section>
      <section aria-labelledby="active-title">
        <h2 id="active-title">Aktif Zimmetler</h2>
        <ul>
          {assignments
            .filter((assignment) => assignment.status !== 'KAPANDI')
            .map((assignment) => (
              <li key={assignment.assignment_id}>
                Kişi #{assignment.person_id} · Ekipman #{assignment.equipment_id} ·{' '}
                {assignment.quantity - assignment.returned_qty} adet · Teslim: {assignment.due_date}{' '}
                {canWrite ? (
                  <Button
                    variant="ghost"
                    onClick={() => {
                      setReturnId(assignment.assignment_id)
                      setReturnQty(assignment.quantity - assignment.returned_qty)
                    }}
                  >
                    İade Al
                  </Button>
                ) : null}
              </li>
            ))}
        </ul>
        {returnId !== null && (
          <div aria-label="İade formu">
            <Input
              aria-label="İade miktarı"
              type="number"
              min={1}
              value={returnQty}
              onChange={(e) => setReturnQty(Number(e.target.value))}
            />
            <Select
              aria-label="İade durumu"
              value={returnCondition}
              onChange={(e) => setReturnCondition(e.target.value as typeof returnCondition)}
            >
              <option value="SAGLAM">Sağlam</option>
              <option value="HASARLI">Hasarlı</option>
              <option value="KAYIP">Kayıp</option>
            </Select>
            {returnCondition === 'HASARLI' && (
              <Input
                aria-label="Hasar açıklaması"
                value={faultDescription}
                onChange={(e) => setFaultDescription(e.target.value)}
                placeholder="Hasar açıklaması"
              />
            )}
            <Button onClick={() => void receiveReturn()}>İadeyi Kaydet</Button>
          </div>
        )}
      </section>
    </Page>
  )
}
