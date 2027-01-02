/**
 * /kvkk and /gizlilik (#178): public sample texts about personal data (KVKK, law 6698).
 * When a text changes, raise NOTICE_VERSION in backend/app/core/privacy.py: every member is then
 * asked to read it again.
 */
import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { StetsMark } from '../../shared/ui/Logo'
import { ErrorState, Skeleton } from '../../shared/ui/States'
import { noticeQuery } from './api'
import styles from './Privacy.module.css'
import { PrivacyLinks } from './PrivacyLinks'

function SampleNote() {
  return (
    <InlineAlert
      tone="warning"
      role="status"
      title="Örnek metindir; tesis tarafından gözden geçirilmelidir."
    />
  )
}

function Controller() {
  const notice = useQuery(noticeQuery)
  if (notice.isPending) return <Skeleton lines={3} label="Veri sorumlusu yükleniyor" />
  if (notice.isError) {
    return (
      <ErrorState
        title="Veri sorumlusu bilgisi yüklenemedi"
        onRetry={() => void notice.refetch()}
      />
    )
  }
  return (
    <dl className={styles.controller}>
      <div>
        <dt>Veri sorumlusu</dt>
        <dd>{notice.data.controller_name}</dd>
      </div>
      <div>
        <dt>Adres</dt>
        <dd>{notice.data.controller_address}</dd>
      </div>
      <div>
        <dt>E-posta</dt>
        <dd>{notice.data.controller_email}</dd>
      </div>
      <div>
        <dt>Metin sürümü</dt>
        <dd>{notice.data.version}</dd>
      </div>
    </dl>
  )
}

/** Also shown at the first login of a member whose account was opened by the staff. */
export function NoticeText() {
  return (
    <div className={styles.text}>
      <SampleNote />
      <p>
        Bu metin, 6698 sayılı Kişisel Verilerin Korunması Kanunu (KVKK) madde 10 uyarınca, STETS
        uygulamasını kullanan üyeleri ve tesis personelini bilgilendirmek için hazırlanmıştır.
      </p>

      <h2>1. Veri sorumlusu</h2>
      <Controller />

      <h2>2. Hangi verileri tutuyoruz?</h2>
      <ul>
        <li>
          <b>Kimlik ve iletişim:</b> ad soyad, telefon numarası, e-posta adresi.
        </li>
        <li>
          <b>Fotoğraf (isteğe bağlı):</b> yalnızca siz yüklerseniz veya isteğinizle tesis personeli
          eklerse. Küçültülerek saklanır, konum gibi dosya bilgileri silinir.
        </li>
        <li>
          <b>Randevular:</b> alan, tarih, saat, istenen ekipman, iptal ve erteleme bilgisi.
        </li>
        <li>
          <b>Giriş ve çıkışlar:</b> QR ile geçiş yapılan alan, tarih ve saat.
        </li>
        <li>
          <b>Abonelik ve ödemeler:</b> plan, dönem, ücret, ödenen tutar, ödeme yöntemi ve tarihi.
          Kart bilgisi alınmaz ve saklanmaz.
        </li>
        <li>
          <b>Zimmet:</b> teslim edilen ekipman, teslim ve iade bilgileri.
        </li>
        <li>
          <b>İşlem güvenliği:</b> oturum bilgisi, giriş denemeleri, IP adresi ve yapılan işlemlerin
          kaydı. Parolanın kendisi saklanmaz; yalnızca geri çevrilemeyen özeti tutulur.
        </li>
      </ul>

      <h2>3. Neden ve hangi hukuki sebeple?</h2>
      <ul>
        <li>
          Üyelik, randevu, abonelik, ödeme ve zimmet işlemlerini yürütmek: sözleşmenin kurulması ve
          ifası (KVKK m. 5/2-c).
        </li>
        <li>Ödeme kayıtlarını saklamak: hukuki yükümlülüğün yerine getirilmesi (KVKK m. 5/2-ç).</li>
        <li>
          Alan girişlerini ve sistem güvenliğini sağlamak: bir hakkın korunması ve meşru menfaat
          (KVKK m. 5/2-e ve 5/2-f).
        </li>
        <li>
          Fotoğrafınızla, girişte kimliğinizin görevli tarafından gözle kontrol edilmesi: açık
          rızanız (KVKK m. 5/1). Onayı kimin, ne zaman verdiği fotoğrafla birlikte saklanır ve
          onunla birlikte silinir; denetim günlüğünde işlem kaydı kalır. Fotoğraf yüz tanıma için
          kullanılmaz. Fotoğraf vermek zorunlu değildir; vermezseniz hizmetler değişmez ve fotoğrafı
          istediğiniz zaman kaldırabilirsiniz.
        </li>
      </ul>
      <p>
        Veriler, sizin veya tesis personelinin uygulamaya girdiği bilgilerden ve QR okutmalarından
        elektronik ortamda toplanır.
      </p>

      <h2>4. Ne kadar süre saklanır?</h2>
      <p>
        Kimlik ve iletişim bilgileriniz üyelik hesabınız bulunduğu sürece saklanır. Silme talebiniz
        onaylandığında adınız “Silinmiş Üye” olarak değiştirilir, telefonunuz, e-postanız ve
        fotoğrafınız silinir, hesabınız kapanır. Kaldırdığınız fotoğraf hemen silinir. Geçmiş
        randevu, ödeme ve denetim kayıtları, yasal yükümlülükler ve tesis raporları için bu anonim
        adla kalır.
      </p>

      <h2>5. Verileri kim görebilir?</h2>
      <ul>
        <li>
          <b>Yönetici:</b> bütün kayıtlar ve denetim günlüğü.
        </li>
        <li>
          <b>Teknik Personel:</b> üye iletişim bilgileri ve fotoğrafı, randevular, girişler,
          abonelikler ve ödemeler.
        </li>
        <li>
          <b>Depo Sorumlusu:</b> ad soyad, ekipman talepleri ve zimmetler; fotoğrafı görmez. Telefon
          numarası maskeli görünür (0532 *** ** 12); açık numara yalnızca iadesi bekleyen zimmetin
          ayrıntısındadır.
        </li>
        <li>
          <b>Üye:</b> yalnızca kendi verileri.
        </li>
      </ul>
      <p>
        Uygulama bir bulut sunucusunda barındırılır; barındırma sağlayıcısı veri işleyen sıfatıyla
        hareket eder ve sunucuları yurt dışında bulunabilir (KVKK m. 9). Bunun dışında veriler
        üçüncü kişilerle paylaşılmaz; yalnızca kanunen zorunlu olduğunda yetkili kurumlara
        verilebilir.
      </p>

      <h2>6. Haklarınız (KVKK madde 11)</h2>
      <ul>
        <li>Kişisel verinizin işlenip işlenmediğini öğrenmek ve işlenmişse bilgi istemek,</li>
        <li>İşlenme amacını ve amacına uygun kullanılıp kullanılmadığını öğrenmek,</li>
        <li>Yurt içinde veya yurt dışında aktarıldığı üçüncü kişileri bilmek,</li>
        <li>Eksik veya yanlış işlenmişse düzeltilmesini istemek,</li>
        <li>Kanundaki şartlar çerçevesinde silinmesini veya yok edilmesini istemek,</li>
        <li>Düzeltme ve silmenin, verinin aktarıldığı üçüncü kişilere bildirilmesini istemek,</li>
        <li>
          Yalnızca otomatik sistemlerle yapılan analizin aleyhinize sonuç doğurmasına itiraz etmek,
        </li>
        <li>Kanuna aykırı işleme nedeniyle zarara uğrarsanız zararın giderilmesini istemek.</li>
      </ul>
      <p>
        Üyeler verilerini uygulamadaki “Verilerim” sayfasından indirebilir ve silme talebinde
        bulunabilir. Diğer başvurular veri sorumlusunun adresine veya e-postasına yapılır.
        Başvurular en geç otuz gün içinde yanıtlanır. Yanıttan memnun kalmazsanız Kişisel Verileri
        Koruma Kurulu’na şikâyette bulunabilirsiniz.
      </p>
    </div>
  )
}

function PublicPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className={styles.public}>
      <title>{`${title} — STETS`}</title>
      <header className={styles.publicHead}>
        <Link to="/" className={styles.home}>
          <StetsMark size={32} />
          STETS
        </Link>
      </header>
      <main className={styles.publicMain}>
        <h1>{title}</h1>
        {children}
      </main>
      <PrivacyLinks />
    </div>
  )
}

export function NoticePage() {
  return (
    <PublicPage title="Aydınlatma Metni">
      <NoticeText />
    </PublicPage>
  )
}

export function PolicyPage() {
  return (
    <PublicPage title="Gizlilik Politikası">
      <div className={styles.text}>
        <SampleNote />
        <p>
          STETS, spor tesisinin randevu, abonelik, ekipman ve bakım işlerini yürütür. Burada hangi
          verinin neden işlendiğini değil, uygulamanın gizliliğinizi nasıl koruduğunu anlatıyoruz.
          Ayrıntılar için <Link to="/kvkk">Aydınlatma Metni</Link>’ni okuyun.
        </p>

        <h2>Veri sorumlusu</h2>
        <Controller />

        <h2>Reklam ve mesaj yok</h2>
        <p>
          SMS, e-posta veya reklam mesajı göndermiyoruz. Bildirimler yalnızca uygulamanın içinde
          görünür. Verileriniz satılmaz, reklam ve ölçüm araçlarıyla paylaşılmaz.
        </p>

        <h2>Çerezler</h2>
        <p>
          Yalnızca giriş yapabilmeniz için zorunlu olan oturum çerezi kullanılır. Oturum, 30 dakika
          işlem yapılmadığında kapanır. Reklam, izleme veya istatistik çerezi yoktur; bu nedenle
          çerez onayı istenmez.
        </p>
        <p>
          “Beni Hatırla” seçilirse e-posta adresiniz ve bazı ekran tercihleri yalnızca kendi
          tarayıcınızda saklanır.
        </p>

        <h2>Kamera</h2>
        <p>
          QR okutmak için kamera izni istenir. Görüntü yalnızca cihazınızda işlenir; kaydedilmez ve
          sunucuya gönderilmez. Kendi isteğinizle çekip yüklediğiniz üye fotoğrafı bunun dışındadır.
        </p>

        <h2>Güvenlik</h2>
        <ul>
          <li>Parolalar geri çevrilemeyen özet olarak saklanır.</li>
          <li>Her rol yalnızca işi için gereken bilgileri görür.</li>
          <li>Önemli işlemler denetim günlüğüne yazılır.</li>
        </ul>

        <h2>Verileriniz üzerindeki kontrolünüz</h2>
        <p>
          Üyeler “Verilerim” sayfasından bütün verilerini PDF veya JSON olarak indirebilir ve
          verilerinin silinmesini talep edebilir. Onaylanan talepte hesap kapanır, ad, telefon,
          e-posta ve fotoğraf silinir; geçmiş kayıtlar anonim adla kalır.
        </p>
      </div>
    </PublicPage>
  )
}
