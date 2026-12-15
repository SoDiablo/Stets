/**
 * Zimmet / İade — screen 9.4, route /zimmet.
 * Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01 … M2-HUS-06.
 *
 * UI-1 (SoDiablo): the screen was crowded in meeting 2. The tabs now show only their own
 * panel, the persons tab has one filter row and the add/edit fields live in a modal, and the
 * assignment form and the assignment list have a card each. No behaviour or API call changed.
 */
import { useCallback, useEffect, useState, type ChangeEvent, type KeyboardEvent } from 'react'
import { Link } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { assignmentsApi, personsApi } from './api'
import type { Person, PersonType } from './api'
import { usePermission } from '../../shared/hooks/useAuth'
import { personTypeLabel, userActiveLabel, userActiveTone } from '../../shared/labels/tr'
import { formatDate } from '../../shared/format'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Field, Input, Select } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { Page } from '../../shared/ui/Page'
import { EmptyState, NoResults } from '../../shared/ui/States'
import { TabPanel, Tabs } from '../../shared/ui/Tabs'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { SearchInput } from '../../shared/ui/Toolbar'
import { useToast } from '../../shared/ui/toast-context'
import styles from './AssignmentsPage.module.css'

const PAGE_SIZE = 20

const NO_PERSON_FILTERS = { q: '', person_type: '' as PersonType | '', team_unit: '' }

type FormTarget = { mode: 'create' } | { mode: 'edit'; person: Person }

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
  const [filters, setFilters] = useState(NO_PERSON_FILTERS)
  // Changing the key clears the search box when the filters are cleared.
  const [searchKey, setSearchKey] = useState(0)
  const [formTarget, setFormTarget] = useState<FormTarget | null>(null)
  const [name, setName] = useState('')
  const [type, setType] = useState<PersonType | ''>('')
  const [team, setTeam] = useState('')
  const [phone, setPhone] = useState('')
  const [personFieldErrors, setPersonFieldErrors] = useState<{
    name?: string
    type?: string
  }>({})
  const [formError, setFormError] = useState<ApiError | null>(null)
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
  const [returnError, setReturnError] = useState<ApiError | null>(null)
  const [exceptionPersonId, setExceptionPersonId] = useState<number | null>(null)
  const [exceptionReason, setExceptionReason] = useState('')
  const [exceptionError, setExceptionError] = useState<string | null>(null)

  const load = useCallback(
    () =>
      personsApi
        .list({
          q: filters.q || undefined,
          person_type: filters.person_type || undefined,
          team_unit: filters.team_unit.trim() || undefined,
          page: peoplePage,
          page_size: PAGE_SIZE,
        })
        .then((r) => {
          setPeople(r.items)
          setPeopleTotal(r.total)
        })
        .catch(() => undefined),
    [filters.person_type, filters.q, filters.team_unit, peoplePage],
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
      .list({ page: assignmentsPage, page_size: PAGE_SIZE, overdue_only: overdueOnly })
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

  const updateFilters = (change: Partial<typeof NO_PERSON_FILTERS>) => {
    setFilters((current) => ({ ...current, ...change }))
    setPeoplePage(1)
  }
  const clearFilters = () => {
    setFilters(NO_PERSON_FILTERS)
    setSearchKey((key) => key + 1)
  }
  const filtersActive = filters.q !== '' || filters.person_type !== '' || filters.team_unit !== ''

  const openCreate = () => {
    setName('')
    setType('')
    setTeam('')
    setPhone('')
    setPersonFieldErrors({})
    setFormError(null)
    setFormTarget({ mode: 'create' })
  }
  const openEdit = (person: Person) => {
    setName(person.full_name)
    setType(person.person_type)
    setTeam(person.team_unit ?? '')
    setPhone(person.phone ?? '')
    setPersonFieldErrors({})
    setFormError(null)
    setFormTarget({ mode: 'edit', person })
  }
  const closeForm = () => {
    setFormTarget(null)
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
      const isEditing = formTarget?.mode === 'edit'
      const body = {
        full_name: name.trim(),
        person_type: type as PersonType,
        team_unit: team.trim() || undefined,
        phone: phone.trim() || undefined,
      }
      if (isEditing && formTarget?.mode === 'edit') {
        await personsApi.update(formTarget.person.person_id, body)
      } else {
        await personsApi.create(body)
      }
      closeForm()
      await load()
      toast.show(isEditing ? 'Kişi güncellendi.' : 'Kişi oluşturuldu.')
    } catch (error) {
      if (error instanceof ApiError) setFormError(error)
      else
        toast.show(
          formTarget?.mode === 'edit' ? 'Kişi güncellenemedi.' : 'Kişi oluşturulamadı.',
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
        page_size: PAGE_SIZE,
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
        page_size: PAGE_SIZE,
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
        <Link className={styles.link} to={`/zimmet/kisiler/${person.person_id}`}>
          {person.full_name}
        </Link>
      ),
    },
    {
      key: 'type',
      header: 'Tür',
      render: (person) => (
        <Badge tone={person.person_type === 'SPORCU' ? 'info' : 'neutral'}>
          {personTypeLabel[person.person_type]}
        </Badge>
      ),
    },
    { key: 'team', header: 'Birim / Takım', render: (person) => person.team_unit ?? '—' },
    {
      key: 'status',
      header: 'Durum',
      render: (person) => (
        <Badge tone={person.is_active ? userActiveTone.true : userActiveTone.false}>
          {person.is_active ? userActiveLabel.true : userActiveLabel.false}
        </Badge>
      ),
    },
    {
      key: 'exception',
      header: 'İstisna',
      render: (person) =>
        person.has_open_assignment_exception ? <Badge tone="warning">Açık</Badge> : '',
    },
    ...(canWrite
      ? [
          {
            key: 'actions',
            header: 'İşlemler',
            align: 'actions' as const,
            render: (person: Person) => (
              <span className={styles.actions}>
                <Button variant="ghost" onClick={() => openEdit(person)}>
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
              </span>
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
        assignment.is_overdue ? (
          <Badge tone="danger">
            Gecikmiş ·{' '}
            {Math.max(
              1,
              Math.floor(
                (Date.now() - new Date(`${assignment.due_date}T00:00:00`).getTime()) / 86400000,
              ),
            )}{' '}
            gün
          </Badge>
        ) : assignment.status === 'KAPANDI' ? (
          <Badge tone="neutral">Kapandı</Badge>
        ) : (
          <Badge tone="success">Açık</Badge>
        ),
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

  const selectedEquipment = equipment.find((item) => String(item.equipment_id) === equipmentId)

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
      {tab === 'persons' ? (
        <TabPanel idPrefix="assignments" tabKey="persons">
          <Card
            title="Kişiler"
            padded
            action={canWrite ? <Button onClick={openCreate}>Kişi Ekle</Button> : undefined}
          >
            <div className={styles.toolbarRow}>
              <SearchInput
                key={searchKey}
                label="Kişi ara"
                placeholder="Kişi ara"
                onSearch={(q) => updateFilters({ q })}
              />
              <Select
                aria-label="Filtre: Kişi türü"
                value={filters.person_type}
                onChange={(event) =>
                  updateFilters({ person_type: event.target.value as PersonType | '' })
                }
              >
                <option value="">Tümü</option>
                <option value="PERSONEL">Personel</option>
                <option value="SPORCU">Sporcu</option>
              </Select>
              <Input
                aria-label="Filtre: Takım / birim"
                placeholder="Takım / birim filtrele"
                value={filters.team_unit}
                onChange={(event) => updateFilters({ team_unit: event.target.value })}
                onKeyDown={key}
              />
            </div>
            {people.length === 0 && filtersActive ? (
              <NoResults query={filters.q || undefined} noun="kişi" onClear={clearFilters} />
            ) : people.length === 0 ? (
              <EmptyState
                title="Henüz kişi yok"
                action={canWrite ? <Button onClick={openCreate}>Kişi Ekle</Button> : undefined}
              >
                {canWrite
                  ? 'İlk kişiyi ekleyerek zimmet takibine başlayın.'
                  : 'Kişiler Depo Sorumlusu tarafından eklendiğinde burada görünür.'}
              </EmptyState>
            ) : (
              <>
                <Table
                  columns={personColumns}
                  rows={people}
                  rowKey={(person) => person.person_id}
                  caption="Kişi listesi"
                />
                <Pagination
                  total={peopleTotal}
                  page={peoplePage}
                  pageSize={PAGE_SIZE}
                  onPageChange={setPeoplePage}
                  ofNoun="kişiden"
                />
              </>
            )}
          </Card>
        </TabPanel>
      ) : null}
      {tab === 'assignments' ? (
        <TabPanel idPrefix="assignments" tabKey="assignments">
          <Card title="Zimmet Ver" padded>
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
            <div className={styles.formGrid}>
              <Field label="Kişi">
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
              </Field>
              <Field
                label="Ekipman"
                hint={
                  selectedEquipment ? `Kullanılabilir: ${selectedEquipment.stock_qty}` : undefined
                }
              >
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
              </Field>
              <Field label="Miktar">
                <Input
                  aria-label="Miktar"
                  type="number"
                  min={1}
                  value={quantity}
                  onChange={(e) => setQuantity(Number(e.target.value))}
                />
              </Field>
              <Field label="Teslim tarihi">
                <Input
                  aria-label="Teslim tarihi"
                  type="date"
                  value={dueDate}
                  onChange={(e) => setDueDate(e.target.value)}
                />
              </Field>
            </div>
            {canWrite || isManager ? (
              <div className={styles.formActions}>
                <Button onClick={() => void createAssignment()}>Zimmet Ver</Button>
              </div>
            ) : null}
            {isManager && (exceptionPersonId !== null || returnError?.rule === 'BR-09') ? (
              <div className={styles.exception} aria-label="Yönetici istisnası formu">
                <InlineAlert tone="warning" title="Yönetici onayı gerekli" rule="BR-09">
                  Bu kişinin gecikmiş zimmeti var. Yeni zimmet için Yönetici istisnası tanımanız
                  gerekiyor.
                </InlineAlert>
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
          </Card>
          <Card
            title="Aktif Zimmetler"
            padded
            action={
              <label className={styles.toggle}>
                <input
                  type="checkbox"
                  aria-label="Yalnız gecikmiş zimmetler"
                  checked={overdueOnly}
                  onChange={(event) => {
                    setOverdueOnly(event.target.checked)
                    setAssignmentsPage(1)
                  }}
                />
                Yalnız gecikmiş zimmetler
              </label>
            }
          >
            {returnError ? (
              <InlineAlert tone="danger" title="İşlem başarısız" rule={returnError.rule}>
                {returnError.message}
              </InlineAlert>
            ) : null}
            <Table
              columns={assignmentColumns}
              rows={assignments}
              rowKey={(assignment) => assignment.assignment_id}
              caption="Zimmet listesi"
            />
            <Pagination
              total={assignmentsTotal}
              page={assignmentsPage}
              pageSize={PAGE_SIZE}
              onPageChange={setAssignmentsPage}
              ofNoun="zimmetten"
            />
            {returnId !== null ? (
              <div className={styles.returnBox} aria-label="İade formu">
                <Field label="İade miktarı">
                  <Input
                    aria-label="İade miktarı"
                    type="number"
                    min={1}
                    value={returnQty}
                    onChange={(e) => setReturnQty(Number(e.target.value))}
                  />
                </Field>
                <Field label="İade durumu">
                  <Select
                    aria-label="İade durumu"
                    value={returnCondition}
                    onChange={(e) => setReturnCondition(e.target.value as typeof returnCondition)}
                  >
                    <option value="SAGLAM">Sağlam</option>
                    <option value="HASARLI">Hasarlı</option>
                    <option value="KAYIP">Kayıp</option>
                  </Select>
                </Field>
                {returnCondition === 'HASARLI' ? (
                  <Field label="Hasar açıklaması">
                    <Input
                      aria-label="Hasar açıklaması"
                      value={faultDescription}
                      onChange={(e) => setFaultDescription(e.target.value)}
                      placeholder="Hasar açıklaması"
                    />
                  </Field>
                ) : null}
                <div className={styles.formActions}>
                  <Button onClick={() => void receiveReturn()}>İadeyi Kaydet</Button>
                </div>
              </div>
            ) : null}
          </Card>
        </TabPanel>
      ) : null}
      <Modal
        open={formTarget !== null}
        onClose={closeForm}
        title={formTarget?.mode === 'edit' ? 'Kişiyi Düzenle' : 'Kişi Ekle'}
        footer={
          <>
            <Button variant="secondary" onClick={closeForm}>
              Vazgeç
            </Button>
            <Button onClick={() => void savePerson()}>
              {formTarget?.mode === 'edit' ? 'Değişiklikleri Kaydet' : 'Kişi Ekle'}
            </Button>
          </>
        }
      >
        {formError ? (
          <InlineAlert tone="danger" title="Kişi oluşturulamadı" rule={formError.rule}>
            {formError.message}
          </InlineAlert>
        ) : null}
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
        <Field label="Birim / Takım">
          <Input
            aria-label="Birim veya takım"
            placeholder="Birim / Takım"
            value={team}
            onChange={change(setTeam)}
          />
        </Field>
        <Field label="Telefon">
          <Input
            aria-label="Telefon"
            placeholder="Telefon"
            value={phone}
            onChange={change(setPhone)}
          />
        </Field>
      </Modal>
    </Page>
  )
}
