/**
 * Zimmet / İade — screen 9.4, route /zimmet.
 * Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01 … M2-HUS-06.
 * Replace the placeholder with the real screen; keep <Page> from shared/ui for the title.
 */
import { useCallback, useEffect, useState, type ChangeEvent, type KeyboardEvent } from 'react'
import { Link } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { assignmentsApi, personsApi } from './api'
import type { Person, PersonType } from './api'
import { formatDate } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { Card } from '../../shared/ui/Card'
import { Page } from '../../shared/ui/Page'
import { Button } from '../../shared/ui/Button'
import { Field, Input, Select } from '../../shared/ui/Field'
import { TabPanel, Tabs } from '../../shared/ui/Tabs'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { useToast } from '../../shared/ui/toast-context'

export function AssignmentsPage() {
  const toast = useToast()
  const { hasRole } = usePermission()
  const canWrite = hasRole('DEPO_SORUMLUSU')
  const isManager = hasRole('YONETICI')
  const [tab, setTab] = useState<'persons' | 'assignments'>('persons')
  const [people, setPeople] = useState<Person[]>([])
  const [allPeople, setAllPeople] = useState<Person[]>([])
  const [peoplePage, setPeoplePage] = useState(1)
  const [peopleTotal, setPeopleTotal] = useState(0)
  const [name, setName] = useState('')
  const [type, setType] = useState<PersonType | ''>('')
  const [team, setTeam] = useState('')
  const [phone, setPhone] = useState('')
  const [editingPersonId, setEditingPersonId] = useState<number | null>(null)
  const [q, setQ] = useState('')
  const [filterType, setFilterType] = useState<PersonType | ''>('')
  const [filterTeam, setFilterTeam] = useState('')
  const [assignments, setAssignments] = useState<
    Awaited<ReturnType<typeof assignmentsApi.list>>['items']
  >([])
  const [assignmentsPage, setAssignmentsPage] = useState(1)
  const [assignmentsTotal, setAssignmentsTotal] = useState(0)
  const [overdueOnly, setOverdueOnly] = useState(false)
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
  const [personFieldErrors, setPersonFieldErrors] = useState<{
    name?: string
    type?: string
  }>({})
  const [returnError, setReturnError] = useState<ApiError | null>(null)
  const [exceptionPersonId, setExceptionPersonId] = useState<number | null>(null)
  const [exceptionReason, setExceptionReason] = useState('')
  const [exceptionError, setExceptionError] = useState<string | null>(null)
  const load = useCallback(
    () =>
      personsApi
        .list({
          q: q || undefined,
          person_type: filterType || undefined,
          team_unit: filterTeam.trim() || undefined,
          page: peoplePage,
          page_size: 20,
        })
        .then((r) => {
          setPeople(r.items)
          setPeopleTotal(r.total)
        })
        .catch(() => undefined),
    [filterTeam, filterType, peoplePage, q],
  )
  useEffect(() => {
    void load()
  }, [load])
  useEffect(() => {
    void personsApi
      .list({ page: 1, page_size: 100 })
      .then((r) => setAllPeople(r.items))
      .catch(() => undefined)
    void assignmentsApi
      .list({ page: assignmentsPage, page_size: 20, overdue_only: overdueOnly })
      .then((r) => {
        setAssignments(r.items)
        setAssignmentsTotal(r.total)
      })
      .catch(() => undefined)
    void assignmentsApi
      .equipment()
      .then((r) => setEquipment(r.items))
      .catch(() => undefined)
  }, [assignmentsPage, overdueOnly])
  const resetPersonForm = () => {
    setEditingPersonId(null)
    setName('')
    setType('')
    setTeam('')
    setPhone('')
    setPersonFieldErrors({})
    setFormError(null)
  }
  const editPerson = (person: Person) => {
    setEditingPersonId(person.person_id)
    setName(person.full_name)
    setType(person.person_type)
    setTeam(person.team_unit ?? '')
    setPhone(person.phone ?? '')
    setPersonFieldErrors({})
    setFormError(null)
  }
  const savePerson = async () => {
    const errors: typeof personFieldErrors = {}
    if (!name.trim()) errors.name = 'Ad Soyad zorunludur.'
    if (!type) errors.type = 'Kişi türü zorunludur.'
    if (Object.keys(errors).length > 0) {
      setPersonFieldErrors(errors)
      return
    }
    setPersonFieldErrors({})
    setFormError(null)
    try {
      const isEditing = editingPersonId !== null
      const body = {
        full_name: name.trim(),
        person_type: type as PersonType,
        team_unit: team.trim() || undefined,
        phone: phone.trim() || undefined,
      }
      if (editingPersonId === null) {
        await personsApi.create(body)
      } else {
        await personsApi.update(editingPersonId, body)
      }
      resetPersonForm()
      await load()
      toast.show(isEditing ? 'Kişi güncellendi.' : 'Kişi oluşturuldu.')
    } catch (error) {
      if (error instanceof ApiError) setFormError(error)
      else
        toast.show(
          editingPersonId === null ? 'Kişi oluşturulamadı.' : 'Kişi güncellenemedi.',
          'error',
        )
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
    setExceptionError(null)
    try {
      await assignmentsApi.create({
        person_id: Number(personId),
        equipment_id: Number(equipmentId),
        quantity,
        due_date: dueDate,
      })
      const refreshed = await assignmentsApi.list({
        page: assignmentsPage,
        page_size: 20,
        overdue_only: overdueOnly,
      })
      setAssignments(refreshed.items)
      setAssignmentsTotal(refreshed.total)
      toast.show('Zimmet verildi.')
    } catch (error) {
      if (error instanceof ApiError) {
        setReturnError(error)
        if (isManager && error.rule === 'BR-09') setExceptionPersonId(Number(personId))
      } else toast.show('Zimmet verilemedi.', 'error')
    }
  }
  const grantException = async () => {
    if (exceptionPersonId === null || exceptionReason.trim().length < 5) {
      setExceptionError('Gerekçe en az 5 karakter olmalıdır.')
      return
    }
    try {
      await personsApi.grantAssignmentException(exceptionPersonId, exceptionReason.trim())
      setExceptionReason('')
      setExceptionPersonId(null)
      await personsApi.list({ page: 1, page_size: 100 }).then((r) => setAllPeople(r.items))
      toast.show('Yönetici istisnası tanındı.')
    } catch (error) {
      if (error instanceof ApiError) setExceptionError(error.message)
      else toast.show('İstisna tanınamadı.', 'error')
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
      const refreshed = await assignmentsApi.list({
        page: assignmentsPage,
        page_size: 20,
        overdue_only: overdueOnly,
      })
      setAssignments(refreshed.items)
      setAssignmentsTotal(refreshed.total)
      setReturnId(null)
      setFaultDescription('')
      toast.show('İade kaydedildi.')
    } catch (error) {
      if (error instanceof ApiError) setReturnError(error)
      else toast.show('İade kaydedilemedi.', 'error')
    }
  }
  const personColumns: Column<Person>[] = [
    {
      key: 'name',
      header: 'Ad Soyad',
      render: (person) => (
        <Link to={`/zimmet/kisiler/${person.person_id}`}>
          <CellText
            main={person.full_name}
            sub={person.person_type === 'PERSONEL' ? 'Personel' : 'Sporcu'}
          />
        </Link>
      ),
    },
    { key: 'team', header: 'Birim / Takım', render: (person) => person.team_unit ?? '—' },
    { key: 'status', header: 'Durum', render: (person) => (person.is_active ? 'Aktif' : 'Pasif') },
    {
      key: 'exception',
      header: 'İstisna',
      render: (person) => (person.has_open_assignment_exception ? 'Açık' : '—'),
    },
    ...(canWrite
      ? [
          {
            key: 'actions',
            header: 'İşlemler',
            align: 'actions' as const,
            render: (person: Person) => (
              <>
                <Button variant="ghost" onClick={() => editPerson(person)}>
                  Düzenle
                </Button>
                <Button
                  variant="ghost"
                  onClick={() =>
                    void personsApi.status(person.person_id, !person.is_active).then(load)
                  }
                >
                  {person.is_active ? 'Pasife Al' : 'Aktifleştir'}
                </Button>
              </>
            ),
          },
        ]
      : []),
  ]
  const assignmentColumns: Column<
    Awaited<ReturnType<typeof assignmentsApi.list>>['items'][number]
  >[] = [
    { key: 'person', header: 'Kişi', render: (assignment) => assignment.person.full_name },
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
      header: 'Açık Miktar',
      align: 'num',
      render: (assignment) => assignment.open_qty,
    },
    { key: 'due', header: 'İade Tarihi', render: (assignment) => formatDate(assignment.due_date) },
    {
      key: 'status',
      header: 'Durum',
      render: (assignment) =>
        assignment.is_overdue
          ? `Gecikmiş · ${Math.max(
              1,
              Math.floor(
                (Date.now() - new Date(`${assignment.due_date}T00:00:00`).getTime()) / 86400000,
              ),
            )} gün`
          : assignment.status === 'KAPANDI'
            ? 'Kapandı'
            : 'Açık',
    },
    ...(canWrite
      ? [
          {
            key: 'actions',
            header: 'İşlemler',
            align: 'actions' as const,
            render: (
              assignment: Awaited<ReturnType<typeof assignmentsApi.list>>['items'][number],
            ) =>
              assignment.status !== 'KAPANDI' ? (
                <Button
                  variant="ghost"
                  onClick={() => {
                    setReturnId(assignment.assignment_id)
                    setReturnQty(assignment.open_qty)
                  }}
                >
                  İade Al
                </Button>
              ) : null,
          },
        ]
      : []),
  ]
  return (
    <Page
      title="Zimmet / İade"
      breadcrumb={[{ label: 'Zimmet / İade' }, { label: 'Kişiler' }]}
      wide
    >
      <Tabs
        tabs={[
          { key: 'persons', label: 'Kişiler' },
          { key: 'assignments', label: 'Aktif Zimmetler' },
        ]}
        value={tab}
        onChange={setTab}
        label="Zimmet bölümleri"
        idPrefix="assignments"
      />
      <TabPanel idPrefix="assignments" tabKey="persons">
        <Card>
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
              <Select
                aria-label="Filtre: Kişi türü"
                value={filterType}
                onChange={(event) => {
                  setFilterType(event.target.value as PersonType | '')
                  setPeoplePage(1)
                }}
              >
                <option value="">Tümü</option>
                <option value="PERSONEL">Personel</option>
                <option value="SPORCU">Sporcu</option>
              </Select>
              <Input
                aria-label="Filtre: Takım / birim"
                placeholder="Takım / birim filtrele"
                value={filterTeam}
                onChange={(event) => {
                  setFilterTeam(event.target.value)
                  setPeoplePage(1)
                }}
              />
              <Field label="Ad Soyad" error={personFieldErrors.name}>
                <Input
                  aria-label="Ad soyad"
                  placeholder="Ad Soyad"
                  value={name}
                  onChange={change(setName)}
                />
              </Field>
              <Field label="Kişi türü" error={personFieldErrors.type}>
                <Select
                  aria-label="Kişi türü"
                  value={type}
                  onChange={(e) => setType(e.target.value as PersonType | '')}
                >
                  <option value="">Kişi türü seçin</option>
                  <option value="PERSONEL">Personel</option>
                  <option value="SPORCU">Sporcu</option>
                </Select>
              </Field>
              <Input
                aria-label="Birim veya takım"
                placeholder="Birim / Takım"
                value={team}
                onChange={change(setTeam)}
              />
              <Input
                aria-label="Telefon"
                placeholder="Telefon"
                value={phone}
                onChange={change(setPhone)}
              />
              {canWrite ? (
                <>
                  <Button onClick={() => void savePerson()}>
                    {editingPersonId === null ? 'Kişi Ekle' : 'Değişiklikleri Kaydet'}
                  </Button>
                  {editingPersonId !== null ? (
                    <Button variant="ghost" onClick={resetPersonForm}>
                      Vazgeç
                    </Button>
                  ) : null}
                </>
              ) : null}
            </div>
            {people.length === 0 ? (
              <p role="status">Sonuç bulunamadı.</p>
            ) : (
              <Table
                columns={personColumns}
                rows={people}
                rowKey={(person) => person.person_id}
                caption="Kişi listesi"
              />
            )}
            <Pagination
              total={peopleTotal}
              page={peoplePage}
              pageSize={20}
              onPageChange={setPeoplePage}
              ofNoun="kişiden"
            />
          </section>
        </Card>
      </TabPanel>
      <TabPanel idPrefix="assignments" tabKey="assignments">
        <Card>
          <section aria-labelledby="assign-title">
            {returnError ? (
              <InlineAlert tone="danger" title="İşlem başarısız" rule={returnError.rule}>
                {returnError.message}
              </InlineAlert>
            ) : null}
            {exceptionError ? (
              <InlineAlert tone="danger" title="İstisna tanınamadı" rule="BR-09">
                {exceptionError}
              </InlineAlert>
            ) : null}
            <h2 id="assign-title">Zimmet Ver</h2>
            <Select
              aria-label="Kişi seçin"
              value={personId}
              onChange={(e) => setPersonId(e.target.value)}
            >
              <option value="">Kişi seçin</option>
              {allPeople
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
            {canWrite || isManager ? (
              <Button onClick={() => void createAssignment()}>Zimmet Ver</Button>
            ) : null}
            {isManager && (exceptionPersonId !== null || returnError?.rule === 'BR-09') ? (
              <div aria-label="Yönetici istisnası formu">
                <Field label="Gerekçe">
                  <Input
                    aria-label="Gerekçe"
                    value={exceptionReason}
                    onChange={(event) => setExceptionReason(event.target.value)}
                    placeholder="Gerekçe (en az 5 karakter)"
                  />
                </Field>
                <Button onClick={() => void grantException()}>
                  Yönetici istisnası ile zimmetle
                </Button>
              </div>
            ) : null}
          </section>
          <section aria-labelledby="active-title">
            <h2 id="active-title">Aktif Zimmetler</h2>
            <label>
              <input
                type="checkbox"
                checked={overdueOnly}
                onChange={(event) => {
                  setOverdueOnly(event.target.checked)
                  setAssignmentsPage(1)
                }}
              />
              Yalnız gecikmiş zimmetler
            </label>
            <Table
              columns={assignmentColumns}
              rows={assignments}
              rowKey={(assignment) => assignment.assignment_id}
              caption="Zimmet listesi"
            />
            <Pagination
              total={assignmentsTotal}
              page={assignmentsPage}
              pageSize={20}
              onPageChange={setAssignmentsPage}
              ofNoun="zimmetten"
            />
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
        </Card>
      </TabPanel>
    </Page>
  )
}
