/**
 * Component gallery (development builds only, /tasarim). Mirrors the "Tasarım sistemi" and
 * "Durumlar" pages of design-reference.html so each shared component can be compared with it.
 * Sample people are fictional (D-23).
 */
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import {
  alertTypeLabel,
  alertTypeTone,
  assignmentStatusLabel,
  assignmentStatusTone,
  equipmentStatusLabel,
  equipmentStatusTone,
  facilityStatusLabel,
  facilityStatusTone,
  faultSeverityLabel,
  faultSeverityTone,
  faultStatusLabel,
  faultStatusTone,
  planDueStateLabel,
  planDueStateTone,
  returnConditionLabel,
  returnConditionTone,
  roleLabel,
  stockStateLabel,
  stockStateTone,
  userActiveLabel,
  userActiveTone,
  type RoleName,
} from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { StetsMark } from '../../shared/ui/Logo'
import { Button, IconButton } from '../../shared/ui/Button'
import { Card, StatCard } from '../../shared/ui/Card'
import {
  DateInput,
  DateTimeInput,
  TimeInput,
  Field,
  Input,
  Select,
  Stepper,
  Switch,
  Textarea,
} from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { ConfirmDialog, Modal } from '../../shared/ui/Modal'
import { Page } from '../../shared/ui/Page'
import {
  EmptyState,
  ErrorState,
  ForbiddenState,
  NoResults,
  SessionExpired,
  Skeleton,
} from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { TabPanel, Tabs } from '../../shared/ui/Tabs'
import { useToast } from '../../shared/ui/toast-context'
import { SearchInput, Toolbar } from '../../shared/ui/Toolbar'
import {
  CalendarIcon,
  ClockIcon,
  EditIcon,
  PackageIcon,
  PlusIcon,
  UserCheckIcon,
  WarningIcon,
  WrenchIcon,
} from '../../shared/ui/icons'
import styles from './DesignSystemPage.module.css'

interface DemoUser {
  id: number
  name: string
  email: string
  role: RoleName
  active: boolean
}

const DEMO_USERS: DemoUser[] = [
  {
    id: 1,
    name: 'Zeynep Arslan',
    email: 'zeynep.arslan@stets.local',
    role: 'YONETICI',
    active: true,
  },
  {
    id: 2,
    name: 'Emre Çelik',
    email: 'emre.celik@stets.local',
    role: 'DEPO_SORUMLUSU',
    active: true,
  },
  {
    id: 3,
    name: 'Selin Öztürk',
    email: 'selin.ozturk@stets.local',
    role: 'TEKNIK_PERSONEL',
    active: false,
  },
]

const TABS = [
  { key: 'kullanicilar', label: 'Kullanıcılar' },
  { key: 'denetim', label: 'Denetim Kayıtları' },
] as const

const BADGE_ROWS = [
  [
    'Stok',
    (['YETERLI', 'DUSUK', 'TUKENDI'] as const).map(
      (k) => [stockStateTone[k], stockStateLabel[k]] as const,
    ),
  ],
  [
    'Ürün',
    (['AKTIF', 'PASIF', 'HURDA'] as const).map(
      (k) => [equipmentStatusTone[k], equipmentStatusLabel[k]] as const,
    ),
  ],
  [
    'Zimmet',
    (['ACIK', 'GECIKMIS', 'KAPANDI'] as const).map(
      (k) => [assignmentStatusTone[k], assignmentStatusLabel[k]] as const,
    ),
  ],
  [
    'İade durumu',
    (['SAGLAM', 'HASARLI', 'KAYIP'] as const).map(
      (k) => [returnConditionTone[k], returnConditionLabel[k]] as const,
    ),
  ],
  [
    'Saha',
    (['ACIK', 'BAKIMDA', 'ARIZALI', 'KAPALI'] as const).map(
      (k) => [facilityStatusTone[k], facilityStatusLabel[k]] as const,
    ),
  ],
  [
    'Arıza',
    (['ACIK', 'INCELEMEDE', 'ONARIMDA', 'COZULDU', 'HURDA'] as const).map(
      (k) => [faultStatusTone[k], faultStatusLabel[k]] as const,
    ),
  ],
  [
    'Öncelik',
    (['DUSUK', 'ORTA', 'YUKSEK'] as const).map(
      (k) => [faultSeverityTone[k], faultSeverityLabel[k]] as const,
    ),
  ],
  [
    'Bakım planı',
    (['PLANLANDI', 'BAKIM_YAKLASIYOR', 'BAKIM_GECIKTI'] as const).map(
      (k) => [planDueStateTone[k], planDueStateLabel[k]] as const,
    ),
  ],
  [
    'Uyarı',
    (['DUSUK_STOK', 'BAKIM_YAKLASIYOR', 'BAKIM_GECIKTI', 'IADE_GECIKTI'] as const).map(
      (k) => [alertTypeTone[k], alertTypeLabel[k]] as const,
    ),
  ],
] as const

export function DesignSystemPage() {
  const toast = useToast()
  const [users, setUsers] = useState(DEMO_USERS)
  const [tab, setTab] = useState<(typeof TABS)[number]['key']>('kullanicilar')
  const [page, setPage] = useState(1)
  const [quantity, setQuantity] = useState(5)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [formOpen, setFormOpen] = useState(false)
  const [search, setSearch] = useState('')
  // ?genislik=genis shows the wide page layout (kept in the URL so it can be linked).
  const [searchParams, setSearchParams] = useSearchParams()
  const wide = searchParams.get('genislik') === 'genis'

  const columns: Column<DemoUser>[] = [
    { key: 'name', header: 'Ad Soyad', render: (u) => <CellText main={u.name} /> },
    { key: 'email', header: 'E-posta', render: (u) => u.email },
    { key: 'role', header: 'Rol', render: (u) => roleLabel[u.role] },
    {
      key: 'status',
      header: 'Durum',
      render: (u) => (
        <span className={styles.statusCell}>
          <Badge tone={userActiveTone[String(u.active) as 'true' | 'false']}>
            {userActiveLabel[String(u.active) as 'true' | 'false']}
          </Badge>
          <Switch
            checked={u.active}
            label={`${u.name} hesap durumu`}
            onChange={(active) =>
              setUsers((all) => all.map((x) => (x.id === u.id ? { ...x, active } : x)))
            }
          />
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (u) => (
        <IconButton label={`${u.name} düzenle`}>
          <EditIcon />
        </IconButton>
      ),
    },
  ]

  const widthSwitch = (
    <div className={styles.row} role="group" aria-label="Sayfa genişliği">
      <Button
        variant={wide ? 'secondary' : 'primary'}
        aria-pressed={!wide}
        onClick={() => setSearchParams({}, { replace: true })}
      >
        Varsayılan (1280 px)
      </Button>
      <Button
        variant={wide ? 'primary' : 'secondary'}
        aria-pressed={wide}
        onClick={() => setSearchParams({ genislik: 'genis' }, { replace: true })}
      >
        Geniş
      </Button>
    </div>
  )

  return (
    <Page
      title="Tasarım Sistemi"
      breadcrumb={[{ label: 'Geliştirici' }, { label: 'Bileşenler' }]}
      actions={widthSwitch}
      wide={wide}
    >
      <section className={styles.section}>
        <h2>Sayfa genişliği</h2>
        <Card padded>
          <p className={styles.note}>
            Varsayılan: içerik ortalanır, en fazla 1280 px. Geniş (<code>{'<Page wide>'}</code>):
            kenar çubuğundan sağ kenara kadar tüm genişlik, aynı kenar boşluğuyla. Çok sütunlu liste
            ve tablo sayfaları (stok, zimmet, raporlar) geniş kullanabilir; diğer tüm sayfalar
            varsayılanı kullanır. Şu an: <b>{wide ? 'Geniş' : 'Varsayılan'}</b>.
          </p>
        </Card>
      </section>

      <section className={styles.section}>
        <h2>Marka</h2>
        <Card padded>
          <div className={styles.brandGrid}>
            <div className={styles.brandPanel}>
              <StetsMark size={48} />
              <p className={styles.brandWord}>STETS</p>
              <p className={styles.brandTag}>
                Spor Tesisi ve Ekipman Takip Sistemi. Daha düzenli tesisler, daha verimli spor.
              </p>
            </div>
            <div className={styles.stack}>
              <div className={styles.row}>
                <StetsMark size={96} title="STETS işareti" />
                <StetsMark size={48} />
                <StetsMark size={32} />
                <StetsMark size={16} />
              </div>
              <p className={styles.note}>
                Altıgen (cıvata somunu, top dikişi) içinde forma numarası tarzında pahlı "S". Giriş
                panelinde 48 px, kenar çubuğunda 30 px, sekme simgesinde (favicon.svg) aynı çizim.
              </p>
            </div>
          </div>
        </Card>
      </section>

      <section className={styles.section}>
        <h2>Butonlar</h2>
        <Card padded>
          <div className={styles.stack}>
            <div className={styles.row}>
              <Button icon={<PlusIcon />}>Yeni Ürün Ekle</Button>
              <Button variant="secondary">Vazgeç</Button>
              <Button variant="ghost">Tümünü Gör</Button>
              <Button variant="danger">Pasife Al</Button>
              <IconButton label="Düzenle">
                <EditIcon />
              </IconButton>
            </div>
            <div className={styles.row}>
              <Button busy busyText="Kaydediliyor…">
                Kaydet
              </Button>
              <Button disabled>Kaydet</Button>
              <Button variant="secondary" disabled>
                Vazgeç
              </Button>
              <Button size="lg">Giriş Yap</Button>
              <Button size="lg" busy busyText="Giriş yapılıyor…">
                Giriş Yap
              </Button>
            </div>
          </div>
        </Card>
      </section>

      <section className={styles.section}>
        <h2>Durum etiketleri</h2>
        <Card padded>
          <div className={styles.stack}>
            {BADGE_ROWS.map(([label, badges]) => (
              <div key={label} className={styles.row}>
                <b className={styles.rowLabel}>{label}</b>
                {badges.map(([tone, text]) => (
                  <Badge key={text} tone={tone}>
                    {text}
                  </Badge>
                ))}
              </div>
            ))}
          </div>
        </Card>
      </section>

      <section className={styles.section}>
        <h2>Form alanları ve doğrulama</h2>
        <Card padded>
          <div className={styles.formGrid}>
            <Field label="Ürün adı">
              <Input defaultValue="Futbol Topu" />
            </Field>
            <Field label="Minimum stok" error="Minimum stok 0 veya pozitif tam sayı olmalıdır.">
              <Input defaultValue="-1" />
            </Field>
            <Field label="Kategori" hint="Kategori zorunludur.">
              <Select defaultValue="Toplar">
                <option>Toplar</option>
                <option>Krampon</option>
              </Select>
            </Field>
            <Field label="Miktar">
              <Stepper value={quantity} onChange={setQuantity} max={10} />
            </Field>
            <Field label="Teslim tarihi">
              <DateInput defaultValue="2027-01-07" />
            </Field>
            <Field label="Kapanış başlangıcı">
              <DateTimeInput defaultValue="2027-01-07T21:00" />
            </Field>
            <Field label="Açılış saati">
              <TimeInput defaultValue="08:00" />
            </Field>
            <Field
              label="Arıza açıklaması"
              hint="Hasarlı iade otomatik arıza kaydı açar; stoğa eklenmez (BR-08)."
            >
              <Textarea defaultValue="Dikiş yerinden patlamış." />
            </Field>
            <Field label="Seri numarası" hint="Sayımlı üründe kullanılmaz.">
              <Input disabled placeholder="Sayımlı ürün" />
            </Field>
          </div>
        </Card>
      </section>

      <section className={styles.section}>
        <h2>Bildirimler, diyaloglar</h2>
        <Card padded>
          <div className={styles.stack}>
            <InlineAlert tone="danger" title="Zimmet yapılamadı (BR-04)">
              Zimmet miktarı kullanılabilir stoktan fazla olamaz. Kullanılabilir: 3.
            </InlineAlert>
            <InlineAlert
              tone="warning"
              title="Bu kişinin gecikmiş zimmeti var (BR-09)"
              role="status"
            >
              Yeni zimmet için Yönetici onayı gerekir.
            </InlineAlert>
            <div className={styles.row}>
              <div className={styles.toast}>Stok girişi kaydedildi. Güncel stok: 62 adet.</div>
              <div className={`${styles.toast} ${styles.toastError}`}>
                Kayıt kaydedilemedi. Bağlantınızı kontrol edip tekrar deneyin.
              </div>
            </div>
            <div className={styles.row}>
              <Button variant="secondary" onClick={() => setConfirmOpen(true)}>
                Onay diyaloğunu aç
              </Button>
              <Button variant="secondary" onClick={() => setFormOpen(true)}>
                Form modalını aç
              </Button>
              <Button
                variant="secondary"
                onClick={() => toast.show('Stok girişi kaydedildi. Güncel stok: 62 adet.')}
              >
                Başarı bildirimi göster
              </Button>
              <Button
                variant="secondary"
                onClick={() =>
                  toast.show(
                    'Kayıt kaydedilemedi. Bağlantınızı kontrol edip tekrar deneyin.',
                    'error',
                  )
                }
              >
                Hata bildirimi göster
              </Button>
            </div>
          </div>
        </Card>
      </section>

      <section className={styles.section}>
        <h2>Gösterge kartları</h2>
        <div className={styles.stats}>
          <StatCard
            tone="info"
            icon={<PackageIcon />}
            label="Toplam Ürün"
            value="128"
            subtitle="1.250 adet toplam miktar"
          />
          <StatCard
            tone="warning"
            icon={<WarningIcon />}
            label="Düşük Stok"
            value="3"
            subtitle="ürün minimumda veya altında"
          />
          <StatCard
            tone="success"
            icon={<UserCheckIcon />}
            label="Aktif Zimmet"
            value="42"
            subtitle="kişide bulunan ekipman"
          />
          <StatCard
            tone="danger"
            icon={<ClockIcon strokeWidth={2} />}
            label="Gecikmiş İade"
            value="2"
            subtitle="iade tarihi geçti"
          />
          <StatCard
            tone="danger"
            icon={<WrenchIcon strokeWidth={2} />}
            label="Açık Arıza"
            value="5"
            subtitle="2 yüksek öncelikli"
          />
          <StatCard
            tone="info"
            icon={<CalendarIcon strokeWidth={2} />}
            label="Yaklaşan Bakım"
            value="2"
            subtitle="3 gün içinde · 1 gecikmiş"
          />
        </div>
      </section>

      <section className={styles.section}>
        <h2>Tablo, sekmeler, sayfalama</h2>
        <Card>
          <Tabs
            tabs={TABS}
            value={tab}
            onChange={setTab}
            label="Kullanıcı Yönetimi bölümleri"
            idPrefix="ds"
          />
          <TabPanel idPrefix="ds" tabKey={tab}>
            {tab === 'kullanicilar' ? (
              <>
                <Toolbar>
                  <SearchInput
                    placeholder="Ad veya e-posta ara"
                    label="Kullanıcı ara"
                    onSearch={setSearch}
                  />
                  <Select aria-label="Rol" defaultValue="">
                    <option value="">Tüm Roller</option>
                    <option>Yönetici</option>
                  </Select>
                </Toolbar>
                <Table caption="Kullanıcılar" columns={columns} rows={users} rowKey={(u) => u.id} />
                <Pagination
                  total={128}
                  page={page}
                  pageSize={20}
                  onPageChange={setPage}
                  ofNoun="kullanıcıdan"
                />
                {search ? <p className="visually-hidden">Arama: {search}</p> : null}
              </>
            ) : (
              <EmptyState title="Henüz denetim kaydı yok">
                Kritik işlemler burada listelenecek.
              </EmptyState>
            )}
          </TabPanel>
        </Card>
      </section>

      <section className={styles.section}>
        <h2>Durumlar</h2>
        <div className={styles.states}>
          <Card title="Yükleniyor">
            <Skeleton />
          </Card>
          <Card>
            <EmptyState title="Henüz ürün yok" action={<Button>Yeni Ürün Ekle</Button>}>
              İlk ürünü ekleyerek stok takibine başlayın.
            </EmptyState>
          </Card>
          <Card>
            <NoResults
              query="şort"
              noun="ürün"
              onClear={() => toast.show('Filtreler temizlendi.')}
            />
          </Card>
          <Card>
            <ErrorState onRetry={() => toast.show('Liste yeniden yükleniyor.')} />
          </Card>
          <Card>
            <ForbiddenState />
          </Card>
          <Card>
            <SessionExpired />
          </Card>
        </div>
      </section>

      <ConfirmDialog
        open={confirmOpen}
        title="Ürün pasife alınsın mı?"
        confirmLabel="Pasife Al"
        onCancel={() => setConfirmOpen(false)}
        onConfirm={() => {
          setConfirmOpen(false)
          toast.show('Futbol Topu pasife alındı.')
        }}
      >
        Futbol Topu pasife alınırsa zimmet ve stok çıkışı için seçilemez. Hareket geçmişi korunur.
        İstediğiniz zaman tekrar aktifleştirebilirsiniz.
      </ConfirmDialog>

      <Modal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        title="Yeni Ürün Ekle"
        footer={
          <>
            <Button variant="secondary" onClick={() => setFormOpen(false)}>
              Vazgeç
            </Button>
            <Button onClick={() => setFormOpen(false)}>Ürünü Kaydet</Button>
          </>
        }
      >
        <Field label="Ürün adı">
          <Input />
        </Field>
        <Field label="Kategori">
          <Select defaultValue="">
            <option value="">Seçin</option>
            <option>Toplar</option>
          </Select>
        </Field>
      </Modal>
    </Page>
  )
}
