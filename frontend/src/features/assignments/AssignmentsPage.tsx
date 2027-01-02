/**
 * Zimmet / İade — screen 9.4, route /zimmet.
 * Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01 … M2-HUS-06.
 *
 * UI-1 (SoDiablo): the screen was crowded in meeting 2. The tabs now show only their own
 * panel, the persons tab has one filter row and the add/edit fields live in a modal, and the
 * assignment form and the assignment list have a card each. No behaviour or API call changed.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useState, type ChangeEvent, type KeyboardEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { addDays } from '../maintenance/plan-schema'
import { todayIso } from '../maintenance/record-schema'
import { assignmentsApi, personKeys, personsApi } from './api'
import type { Person, PersonType } from './api'
import { PersonCard } from './PersonCard'
import { usePermission } from '../../shared/hooks/useAuth'
import { useScrollToHash } from '../../shared/hooks/useScrollToHash'
import { personTypeLabel, userActiveLabel, userActiveTone } from '../../shared/labels/tr'
import { formatDate, formatPhone } from '../../shared/format'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Checkbox, DateInput, Field, Input, Select } from '../../shared/ui/Field'
import { NumberField } from '../../shared/ui/NumberField'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { Page } from '../../shared/ui/Page'
import { EmptyState, NoResults } from '../../shared/ui/States'
import { TabPanel, Tabs } from '../../shared/ui/Tabs'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { SearchSelect } from '../../shared/ui/SearchSelect'
import { SearchInput } from '../../shared/ui/Toolbar'
import { phone as phoneSchema } from '../users/user-schema'
import { useToast } from '../../shared/ui/toast-context'
import styles from './AssignmentsPage.module.css'

const PAGE_SIZE = 20
/** Suggested return date of a new zimmet: this many days from today. */
const DEFAULT_DUE_DAYS = 7

const NO_PERSON_FILTERS = {
  q: '',
  person_type: '' as PersonType | '',
  team_unit: '',
  passive: false,
}

type FormTarget = { mode: 'create' } | { mode: 'edit'; person: Person }

export function AssignmentsPage() {
  const toast = useToast()
  const queryClient = useQueryClient()
  const { hasRole } = usePermission()
  const canWrite = hasRole('DEPO_SORUMLUSU')
  const isManager = hasRole('YONETICI')
  /** Yönetici edits persons too; adding one and the status stay with Depo. */
  const canEdit = canWrite || isManager
  // From the dashboard: ?sekme=zimmetler, with &gecikmis=1 or #aktif-zimmetler (the list)
  const [params] = useSearchParams()
  const [tab, setTab] = useState<'persons' | 'assignments'>(
    params.get('sekme') === 'zimmetler' ? 'assignments' : 'persons',
  )
  const [people, setPeople] = useState<Person[]>([])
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
    phone?: string
  }>({})
  const [formError, setFormError] = useState<ApiError | null>(null)
  const [assignments, setAssignments] = useState<
    Awaited<ReturnType<typeof assignmentsApi.list>>['items']
  >([])
  const [assignmentsPage, setAssignmentsPage] = useState(1)
  const [assignmentsTotal, setAssignmentsTotal] = useState(0)
  const [overdueOnly, setOverdueOnly] = useState(params.get('gecikmis') === '1')
  // UI-6 / F4: closed assignments are hidden by default.
  const [showClosed, setShowClosed] = useState(false)
  const [equipment, setEquipment] = useState<
    Awaited<ReturnType<typeof assignmentsApi.equipment>>['items']
  >([])
  /** The person picked in the search; the card shows the fresh record. */
  const [picked, setPicked] = useState<Person | null>(null)
  const [equipmentId, setEquipmentId] = useState('')
  // UI-6 / F1: the quantity is a string while typing.
  const [quantity, setQuantity] = useState('1')
  const [dueDate, setDueDate] = useState(() => addDays(todayIso(), DEFAULT_DUE_DAYS))
  const [returnId, setReturnId] = useState<number | null>(null)
  const [returnQty, setReturnQty] = useState('1')
  const [returnCondition, setReturnCondition] = useState<'SAGLAM' | 'HASARLI' | 'KAYIP'>('SAGLAM')
  const [faultDescription, setFaultDescription] = useState('')
  const [returnError, setReturnError] = useState<ApiError | null>(null)
  // UI-6 / F3: the assignment error is shown once, next to the Zimmet Ver form.
  const [assignmentError, setAssignmentError] = useState<ApiError | null>(null)
  const [exceptionReason, setExceptionReason] = useState('')
  const [exceptionError, setExceptionError] = useState<string | null>(null)

  const load = useCallback(
    () =>
      personsApi
        .list({
          q: filters.q || undefined,
          person_type: filters.person_type || undefined,
          team_unit: filters.team_unit.trim() || undefined,
          is_active: filters.passive ? undefined : true,
          page: peoplePage,
          page_size: PAGE_SIZE,
        })
        .then((r) => {
          setPeople(r.items)
          setPeopleTotal(r.total)
        })
        .catch(() => undefined),
    [filters.passive, filters.person_type, filters.q, filters.team_unit, peoplePage],
  )
  useEffect(() => {
    void load()
  }, [load])
  // "Kullanılabilir" in the form: loaded again after every assignment and return (#138).
  const loadEquipment = useCallback(
    () =>
      assignmentsApi
        .equipment()
        .then((r) => setEquipment(r.items))
        .catch(() => undefined),
    [],
  )
  useEffect(() => {
    void assignmentsApi
      .list({
        page: assignmentsPage,
        page_size: PAGE_SIZE,
        overdue_only: overdueOnly,
        open_only: !showClosed,
      })
      .then((r) => {
        setAssignments(r.items)
        setAssignmentsTotal(r.total)
      })
      .catch(() => undefined)
    void loadEquipment()
  }, [assignmentsPage, overdueOnly, showClosed, loadEquipment])

  const history = useQuery({
    queryKey: personKeys.history(picked?.person_id ?? 0),
    queryFn: ({ signal }) => assignmentsApi.getPersonAssignments(picked?.person_id ?? 0, signal),
    enabled: picked !== null,
  })
  const person = history.data?.person ?? picked
  // The status, not the date: the same test as the BR-09 check on the server.
  const isOverdue = history.data?.assignments.some((item) => item.status === 'GECIKMIS') ?? false
  /** The card and the search results after anything about a person changed. */
  const refreshPersons = () => void queryClient.invalidateQueries({ queryKey: personKeys.all })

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

  /** Depo Sorumlusu sees a member's phone masked and cannot change it (#178). */
  const phoneHidden = phone.includes('*')

  const savePerson = async () => {
    const errors: typeof personFieldErrors = {}
    if (!name.trim()) errors.name = 'Ad Soyad zorunludur.'
    if (!type) errors.type = 'Kişi türü zorunludur.'
    if (!phoneHidden) errors.phone = phoneSchema.safeParse(phone).error?.issues[0].message
    if (Object.values(errors).some(Boolean)) {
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
        phone: phone.trim(),
      }
      if (isEditing && formTarget?.mode === 'edit') {
        await personsApi.update(
          formTarget.person.person_id,
          phoneHidden ? { ...body, phone: undefined } : body,
        )
      } else {
        await personsApi.create(body)
      }
      closeForm()
      refreshPersons()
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
    setAssignmentError(null)
    setExceptionError(null)
    if (!person || !equipmentId) {
      setAssignmentError(
        new ApiError(400, {
          code: 'VALIDATION_ERROR',
          message: person ? 'Ekipman seçin.' : 'Kişi seçin.',
        }),
      )
      return
    }
    const quantityNumber = Number.parseInt(quantity, 10)
    if (!Number.isFinite(quantityNumber) || quantityNumber < 1) {
      setAssignmentError(
        new ApiError(400, {
          code: 'VALIDATION_ERROR',
          message: 'Miktar en az 1 olmalıdır.',
        }),
      )
      return
    }
    try {
      await assignmentsApi.create({
        person_id: person.person_id,
        equipment_id: Number(equipmentId),
        quantity: quantityNumber,
        due_date: dueDate,
      })
      // The person and the date stay: the next product usually goes to the same person.
      setEquipmentId('')
      setQuantity('1')
      refreshPersons()
      void loadEquipment()
      const refreshed = await assignmentsApi.list({
        page: assignmentsPage,
        page_size: PAGE_SIZE,
        overdue_only: overdueOnly,
        open_only: !showClosed,
      })
      setAssignments(refreshed.items)
      setAssignmentsTotal(refreshed.total)
      toast.show('Zimmet verildi.')
    } catch (error) {
      if (error instanceof ApiError) {
        setAssignmentError(error)
        // The card was out of date, or the server knows more than it.
        refreshPersons()
      } else toast.show('Zimmet verilemedi.', 'error')
    }
  }

  const grantException = async () => {
    if (!person || exceptionReason.trim().length < 5) {
      setExceptionError('Gerekçe en az 5 karakter olmalıdır.')
      return
    }
    try {
      await personsApi.grantAssignmentException(person.person_id, exceptionReason.trim())
      setExceptionReason('')
      setExceptionError(null)
      setAssignmentError(null)
      refreshPersons()
      void load()
      toast.show('Yönetici istisnası tanındı.')
    } catch (error) {
      if (error instanceof ApiError) setExceptionError(error.message)
      else toast.show('İstisna tanınamadı.', 'error')
    }
  }

  const receiveReturn = async () => {
    if (returnId === null) return
    setReturnError(null)
    const quantityNumber = Number.parseInt(returnQty, 10)
    if (!Number.isFinite(quantityNumber) || quantityNumber < 1) {
      setReturnError(
        new ApiError(400, {
          code: 'VALIDATION_ERROR',
          message: 'İade miktarı en az 1 olmalıdır.',
        }),
      )
      return
    }
    try {
      await assignmentsApi.return(returnId, {
        quantity: quantityNumber,
        return_condition: returnCondition,
        fault_description: returnCondition === 'HASARLI' ? faultDescription : undefined,
      })
      refreshPersons()
      void loadEquipment()
      const refreshed = await assignmentsApi.list({
        page: assignmentsPage,
        page_size: PAGE_SIZE,
        overdue_only: overdueOnly,
        open_only: !showClosed,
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

  useScrollToHash(assignments.length > 0)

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
    ...(canEdit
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
                {canWrite ? (
                  <Button
                    variant="ghost"
                    onClick={() =>
                      void personsApi.status(person.person_id, !person.is_active).then(() => {
                        refreshPersons()
                        return load()
                      })
                    }
                  >
                    {person.is_active ? 'Pasife Al' : 'Aktifleştir'}
                  </Button>
                ) : null}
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
      // UI-6 / F4: only the two badges the client asked for (Gecikmiş / Kısmi iade).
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
        ) : assignment.open_qty < assignment.quantity ? (
          <Badge tone="warning">Kısmi iade</Badge>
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
                    setReturnQty(String(assignment.open_qty))
                    setReturnCondition('SAGLAM')
                    setFaultDescription('')
                    setReturnError(null)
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
  const isSerial = selectedEquipment?.track_type === 'SERINO'
  // The assignment the return form is working on (UI-6 / F1: the upper bound of the quantity).
  const returnAssignment = assignments.find((assignment) => assignment.assignment_id === returnId)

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
                <option value="UYE">Üye</option>
              </Select>
              <Input
                aria-label="Filtre: Takım / birim"
                placeholder="Takım / birim filtrele"
                value={filters.team_unit}
                onChange={(event) => updateFilters({ team_unit: event.target.value })}
                onKeyDown={key}
              />
              <Checkbox
                label="Pasifleri göster"
                checked={filters.passive}
                onChange={(event) => updateFilters({ passive: event.target.checked })}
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
            {/* UI-6 / F3: the Yönetici sees one error next to the form and the exception
                block only when the selected person is overdue. */}
            {assignmentError ? (
              <InlineAlert tone="danger" title="İşlem başarısız" rule={assignmentError.rule}>
                {assignmentError.message}
              </InlineAlert>
            ) : null}
            {exceptionError ? (
              <InlineAlert tone="danger" title="İstisna tanınamadı" rule="BR-09">
                {exceptionError}
              </InlineAlert>
            ) : null}
            {isManager ? (
              <p className={styles.info}>
                Yönetici yalnızca gecikmiş zimmeti olan kişiler için BR-09 istisnası ile zimmet
                verebilir. Normal zimmet işlemleri Depo Sorumlusu tarafından yapılır.
              </p>
            ) : null}
            <div className={styles.formGrid}>
              <div className={styles.person}>
                <SearchSelect
                  label="Kişi"
                  placeholder="Ad soyad veya telefon"
                  hint={person ? 'Başka bir kişi için yeniden arayın.' : 'Ad veya telefon yazın.'}
                  queryKey={personKeys.search}
                  search={(q, signal) =>
                    personsApi.list({ q, page: 1, page_size: PAGE_SIZE }, signal)
                  }
                  itemKey={(item) => item.person_id}
                  renderItem={(item) => (
                    <>
                      <span>
                        {item.full_name}
                        {item.is_active ? '' : ' (Pasif)'}
                      </span>
                      <span className={styles.muted}>
                        {personTypeLabel[item.person_type]} ·{' '}
                        {item.phone ? formatPhone(item.phone) : 'Telefon yok'}
                      </span>
                    </>
                  )}
                  onSelect={setPicked}
                  onType={() => {
                    // A new person: messages about the old one do not belong to them.
                    setPicked(null)
                    setExceptionError(null)
                    setExceptionReason('')
                    setAssignmentError(null)
                  }}
                />
                {person ? (
                  <PersonCard
                    person={person}
                    openCount={
                      history.data?.assignments.filter((item) => item.status !== 'KAPANDI').length
                    }
                    isOverdue={isOverdue}
                    isManager={isManager}
                    onEdit={canEdit ? () => openEdit(person) : undefined}
                  />
                ) : null}
                {isManager && isOverdue && !person?.has_open_assignment_exception ? (
                  <div className={styles.exception} aria-label="Yönetici istisnası formu">
                    <p className={styles.info}>
                      İstisna tek kullanımlıktır: ilk yapılan zimmet veya randevuda kullanılır.
                    </p>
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
              </div>
              <Field
                label="Ekipman"
                hint={
                  selectedEquipment ? `Kullanılabilir: ${selectedEquipment.stock_qty}` : undefined
                }
              >
                <Select
                  aria-label="Ekipman seçin"
                  value={equipmentId}
                  onChange={(e) => {
                    setEquipmentId(e.target.value)
                    setQuantity('1')
                  }}
                >
                  <option value="">Ekipman seçin</option>
                  {equipment.map((item) => (
                    <option key={item.equipment_id} value={item.equipment_id}>
                      {item.name} · Kullanılabilir: {item.stock_qty}
                    </option>
                  ))}
                </Select>
              </Field>
              {/* UI-6 / F1 + F3: the quantity cannot exceed the available stock. */}
              <NumberField
                label="Miktar"
                value={quantity}
                onChange={setQuantity}
                min={1}
                max={selectedEquipment ? selectedEquipment.stock_qty : undefined}
                disabled={isSerial}
                hint={isSerial ? 'Seri numaralı ürün tek tek zimmetlenir.' : undefined}
              />
              <Field label="Teslim tarihi">
                <DateInput
                  aria-label="Teslim tarihi"
                  value={dueDate}
                  onChange={(e) => setDueDate(e.target.value)}
                />
              </Field>
            </div>
            {canEdit ? (
              <div className={styles.formActions}>
                <Button onClick={() => void createAssignment()}>Zimmet Ver</Button>
              </div>
            ) : null}
          </Card>
          <Card
            id="aktif-zimmetler"
            title="Aktif Zimmetler"
            padded
            action={
              <span className={styles.toggles}>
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
                {/* UI-6 / F4: closed assignments are hidden by default. */}
                <label className={styles.toggle}>
                  <input
                    type="checkbox"
                    aria-label="Kapanan zimmetleri de göster"
                    checked={showClosed}
                    onChange={(event) => {
                      setShowClosed(event.target.checked)
                      setAssignmentsPage(1)
                    }}
                  />
                  Kapanan zimmetleri de göster
                </label>
              </span>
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
                {/* UI-6 / F1: the return quantity uses the shared NumberField. */}
                <NumberField
                  label="İade miktarı"
                  value={returnQty}
                  onChange={setReturnQty}
                  min={1}
                  max={returnAssignment ? returnAssignment.open_qty : undefined}
                />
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
          <InlineAlert
            tone="danger"
            title={formTarget?.mode === 'edit' ? 'Kişi güncellenemedi' : 'Kişi oluşturulamadı'}
            rule={formError.rule}
          >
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
            {/* Only on a member's record: member persons are created with their account. */}
            {formTarget?.mode === 'edit' && formTarget.person.person_type === 'UYE' ? (
              <option value="UYE">Üye</option>
            ) : null}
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
        <Field
          label="Telefon"
          error={personFieldErrors.phone}
          hint={phoneHidden ? 'Üye telefonunu Yönetici veya Teknik Personel düzenler.' : undefined}
        >
          <Input
            disabled={phoneHidden}
            type="tel"
            aria-label="Telefon"
            placeholder="ör. 0532 000 00 00"
            value={phone}
            onChange={change(setPhone)}
          />
        </Field>
      </Modal>
    </Page>
  )
}
