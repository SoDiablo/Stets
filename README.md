# STETS - Spor Tesisi ve Ekipman Takip Sistemi

Tek bir spor tesisi kompleksinin ekipman, stok, zimmet, saha, bakım ve arıza işlerini; üye randevularını, aboneliklerini ve QR ile girişini tek yerden yöneten web tabanlı bir uygulama.

[![CI](https://github.com/SoDiablo/Stets/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/SoDiablo/Stets/actions/workflows/ci.yml)

<a id="cevrimici-demo"></a>

## Çevrim içi demo

Sistemin çalışan bir sürümü, demo verisiyle birlikte **geçici olarak** çevrim içi denenebilir:

**Adres:** https://stets.up.railway.app

| Rol             | E-posta                | Ne görülebilir                                                                     |
| --------------- | ---------------------- | ---------------------------------------------------------------------------------- |
| Yönetici        | `yonetici@stets.local` | Tüm ekranlar, kullanıcı yönetimi, denetim kayıtları, KVKK talepleri                |
| Depo Sorumlusu  | `depo@stets.local`     | Ürünler, stok hareketleri, kişiler, zimmet ve iade, ekipman talepleri, hurda onayı |
| Teknik Personel | `teknik@stets.local`   | Sahalar, bakım, arıza, randevular, üyeler, abonelikler, ödemeler, QR kapıları      |
| Üye             | `uye@stets.local`      | Randevularım, Aboneliğim, QR ile giriş, Bildirimlerim, Verilerim                   |

**Parola:** Bütün demo hesapları aynı parolayı kullanır. Parola güvenlik nedeniyle depoda paylaşılmaz; ders sorumlularına ve müşteri grubuna ayrıca iletilmiştir.

**Önerilen kısa tur (5 dakika):**

1. **Yönetici** ile giriş yapın: dashboard göstergelerini ve uyarıları görün; Ödemeler ekranında geciken ve kısmi ödemeleri inceleyin.
2. **Üye** ile: Randevu Al → boş bir saat seçin; Aboneliğim → bitmek üzere olan aboneliği yenileyin.
3. **Teknik Personel** ile: Ödemeler → yeni dönemin ödemesini kaydedin; Arıza Takibi → onarımdaki arızayı "Çözüldü" yapın.
4. **Depo Sorumlusu** ile: Ekipman Talepleri → bekleyen raket talebini inceleyin; Zimmet / İade → bir zimmetin iadesini alın.
5. **Yönetici** ile: Raporlar → Tahsilat raporunu indirin; Denetim Kayıtları → yaptığınız işlemleri görün.

**Bilinmesi gerekenler:**

- Tüm veriler **kurgusaldır**; gerçek kişi veya kurum bilgisi içermez.
- Demo herkese açık bir test ortamıdır; yapılan değişiklikler kalıcıdır ve demo verisi zaman zaman sıfırlanabilir.
- Demo verisindeki tarihler yüklendiği güne göre oluşturulur (ör. "yarın teslim" olan zimmet ertesi gün gecikmiş görünür).
- API belgeleri: https://stets.up.railway.app/api/docs
- Barındırma: Railway (tek servis: API + arayüz, MySQL veritabanı). Kurulum adımları: [docs/DEPLOY.md](docs/DEPLOY.md).
- Bu ortam geçicidir; 08.01.2027 sunumundan ve ders değerlendirmesinden sonra kapatılacaktır.

<a id="icindekiler"></a>

## İçindekiler

1. [Çevrim içi demo](#cevrimici-demo)
2. [Proje hakkında](#proje-hakkinda)
3. [Ekip ve sorumluluklar](#ekip)
4. [Kapsam](#kapsam)
5. [Proje 3 ile gelenler (Yenilikler)](#yenilikler)
6. [Roller ve yetkiler](#roller)
7. [Özellikler](#ozellikler)
8. [İş süreçleri](#is-surecleri)
9. [Teknoloji yığını](#teknoloji)
10. [Mimari](#mimari)
11. [Klasör yapısı](#klasor-yapisi)
12. [Kurulum](#kurulum)
13. [Demo hesapları ve demo verisi](#demo)
14. [Kullanım kılavuzu](#kullanim)
15. [API](#api)
16. [Testler](#testler)
17. [CI (Sürekli entegrasyon)](#ci)
18. [Geliştirme süreci](#gelistirme)
19. [Proje yönetimi](#proje-yonetimi)
20. [Müşteri toplantıları ve değişiklik talepleri](#toplantilar)
21. [Güvenlik notları](#guvenlik)
22. [Bilinen sınırlamalar](#sinirlamalar)
23. [Sorun giderme](#sorun-giderme)
24. [Ekran görüntüleri](#ekran-goruntuleri)
25. [Yapay zekâ kullanım beyanı](#yapay-zeka)
26. [Lisans](#lisans)

---

<a id="proje-hakkinda"></a>

## Proje hakkında

**Problem.** Spor tesislerinde ekipman, stok, zimmet ve saha bakımı çoğu zaman kâğıt üzerinde veya dağınık tablolarla izlenir. Hangi ekipmanın kimde olduğu, hangi ürünün azaldığı, hangi sahanın bakıma girmesi gerektiği ve hangi arızanın çözülmediği tek bakışta görülemez.

**Amaç.** STETS bu bilgileri tek bir sistemde toplar: stok hareketleri, kişilere verilen zimmetler ve iadeleri, sahaların durumu, periyodik bakımlar ve arıza/onarım süreci. Kritik durumlar (düşük stok, gecikmiş iade, yaklaşan veya geciken bakım) sistem içinde otomatik uyarı olarak gösterilir.

**Proje 3.** MATRİS SRS v2.0 ile sisteme **Üye** rolü eklendi. Üyeler çevrim içi randevu alır, ekipman ister, aboneliklerini izler ve QR ile girip çıkar. Tesis; abonelik planlarını, ödemeleri, kapanışları ve KVKK taleplerini aynı sistemden yönetir.

**Kapsam bilgileri:**

- Tek bir spor tesisi kompleksi için tasarlanmıştır (çoklu tesis yoktur).
- Web tabanlıdır; tarayıcıdan kullanılır, istenirse telefona veya bilgisayara uygulama olarak yüklenir.
- Arayüz Türkçedir.

**Gereksinimler ve geliştirme.** Yazılım gereksinim belirtimi (SRS) **MATRİS** grubu tarafından hazırlanmıştır; sistem **Diamond Code** ekibi tarafından geliştirilmiştir. SRS bu depoda bulunmaz; gereksinim kodları (FR-xx, BR-xx, NFR-xx) bu belgedeki numaralandırmayı izler. Proje 2 kapsamı 10.12.2026 tarihli Kapsam Onay Dokümanı ve 14.12.2026 toplantısındaki değişiklik talepleriyle, Proje 3 kapsamı 30.12.2026 toplantısıyla belirlenmiştir ([docs/proje3/KAPSAM.md](docs/proje3/KAPSAM.md)).

---

<a id="ekip"></a>

## Ekip ve sorumluluklar

**Geliştirici ekip: Diamond Code**

| Üye                       | GitHub                                                 | Modüller                                                                                                                                                                  | Ana gereksinimler                                                              |
| ------------------------- | ------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| Kusai Aksoy (ekip lideri) | [@SoDiablo](https://github.com/SoDiablo)               | Kimlik doğrulama, roller, kullanıcı yönetimi, dashboard, bildirimler, modül entegrasyonu, demo verisi, denetim ekranı düzenlemesi, raporlar, ayarlar, arayüz düzeltmeleri | FR-01–FR-04, FR-05 (parola değiştirme), FR-13, FR-38, FR-39–FR-41, BR-15–BR-17 |
| Lina Nassar               | [@Linassar](https://github.com/Linassar)               | Ürünler, kategoriler, stok hareketleri, düşük stok uyarıları                                                                                                              | FR-06–FR-15, BR-01–BR-03                                                       |
| Hussam Alsharif           | [@HUSSAM-ALSHARIF](https://github.com/HUSSAM-ALSHARIF) | Kişiler, zimmet ve iade, değişiklik talepleri CR-1–CR-4, test senaryoları (T1)                                                                                            | FR-16–FR-22, BR-04–BR-09, FR-36, FR-37, FR-42                                  |
| Hilana Nassar             | [@hilananassar](https://github.com/hilananassar)       | Sahalar, bakım planları ve kayıtları, arıza ve onarım                                                                                                                     | FR-23–FR-35, FR-36 (onarım sonrası stoğa dönüş), BR-10–BR-14                   |

**Proje 3 görevleri:**

| Üye             | İşler                                                                                                                                                     |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Kusai Aksoy     | Üye rolü ve paneli, bildirim merkezi, QR ile giriş-çıkış, abonelik planları ve ödemeler, KVKK, güvenli silme, yedekleme, PWA, Windows betikleri, belgeler |
| Hussam Alsharif | Randevu çekirdeği, iptal ve gecikme kuralları, ekipman talepleri, giriş kuralları ve gelmeme, randevu ve abonelik raporları                               |
| Lina Nassar     | Abonelik türleri ve saat hakkı, ödeme durumu, hurda onayının Depo Sorumlusuna geçmesi                                                                     |
| Hilana Nassar   | Çok branşlı alanlar ve soyunma odaları, alan türüne göre bakım, kapanış ve erteleme, soyunma odası arızaları                                              |

**Müşteri grubu: MATRİS**

| Ad Soyad          | Rol                                   |
| ----------------- | ------------------------------------- |
| Batın Emirhan Taş | Müşteri grubu üyesi                   |
| Caner Kurt        | Müşteri grubu üyesi                   |
| Mert Ateş         | Müşteri grubu üyesi (iletişim kişisi) |
| Yiğithan Alptekin | Müşteri grubu üyesi                   |

---

<a id="kapsam"></a>

## Kapsam

### Proje 3 (MATRİS SRS v2.0)

30.12.2026 toplantısında onaylanan işlerin listesi ve toplantı kararları [docs/proje3/KAPSAM.md](docs/proje3/KAPSAM.md) dosyasındadır; güncel durum [issue #113](https://github.com/SoDiablo/Stets/issues/113) üzerinden izlenir.

| Konu                                                                              | Issue                        |
| --------------------------------------------------------------------------------- | ---------------------------- |
| Üye rolü, kayıt, üye paneli, bildirim merkezi                                     | #114–#117                    |
| QR ile giriş-çıkış, kapı okuyucu, giriş kuralları, otomatik "Gelmedi"             | #118, #124                   |
| Randevu, iptal, gecikme kuralı, ekipman talepleri                                 | #121–#123                    |
| Çok branşlı alanlar, soyunma odaları, alan türüne göre bakım, kapanış ve erteleme | #130–#133                    |
| Abonelik türleri, planlar, fiyat ve indirim, ödemeler, yenileme ve ek süre        | #125–#127, #175, #180        |
| Dashboard, Hızlı İşlemler, randevu / abonelik / tahsilat raporları, hurda onayı   | #119, #128, #129, #182, #192 |
| Üye fotoğrafı, giriş bildirimi, Giriş geçmişim                                    | #188, #189                   |
| KVKK, güvenli silme, yedekleme                                                    | #178                         |
| Yüklenebilir uygulama (PWA), Windows betikleri, hızlı formlar                     | #164–#166                    |

Online ödeme, SMS / e-posta bildirimi, takım yapısı ve mağaza uygulaması kapsam dışıdır.

### Proje 2 (MVP)

MVP **39 gereksinimden** oluşur: Kapsam Onay Dokümanında (10.12.2026) onaylanan 35 gereksinim ve 14.12.2026 toplantısında MVP'ye geri alınan 4 madde (CR-1–CR-4). Tüm maddelerin durumu **Tamamlandı**'dır. PR ve issue numaraları GitHub deposundaki kayıtlardır.

<details>
<summary>Gereksinim listesi (FR / BR kodları, PR ve issue numaraları)</summary>

#### Kimlik doğrulama ve yetkilendirme

| Kod   | Gereksinim                                                           | Durum      | PR / Issue |
| ----- | -------------------------------------------------------------------- | ---------- | ---------- |
| FR-01 | E-posta ve parola ile giriş                                          | Tamamlandı | PR #4      |
| FR-02 | 3 hatalı girişten sonra hesabın 15 dakika kilitlenmesi               | Tamamlandı | PR #4      |
| FR-03 | Her ekran ve işlemin role göre yetkilendirilmesi                     | Tamamlandı | PR #4      |
| FR-04 | Yöneticinin kullanıcı oluşturması, rol ataması, hesabı pasife alması | Tamamlandı | PR #8      |

#### Stok yönetimi

| Kod   | Gereksinim                                                         | Durum      | PR / Issue           |
| ----- | ------------------------------------------------------------------ | ---------- | -------------------- |
| FR-06 | Ürün ekleme, güncelleme ve pasife alma                             | Tamamlandı | PR #69 (#11)         |
| FR-07 | Ürünlerin kategoriye göre sınıflandırılması                        | Tamamlandı | PR #66 (#10)         |
| FR-08 | Her stok giriş/çıkış/düzeltmesinin hareket kaydı olarak saklanması | Tamamlandı | PR #70 (#12)         |
| FR-09 | Stok miktarının hareketle aynı işlemde güncellenmesi               | Tamamlandı | PR #70 (#12)         |
| FR-10 | Stoktan fazla çıkışın engellenmesi                                 | Tamamlandı | PR #70 (#12)         |
| FR-11 | Ad, kategori ve stok durumuna göre arama ve filtreleme             | Tamamlandı | PR #72 (#14)         |
| FR-12 | Minimum seviyede "Düşük Stok" uyarısı üretilmesi                   | Tamamlandı | PR #74 (#13)         |
| FR-13 | Uyarının dashboard'da ve bildirim olarak gösterilmesi              | Tamamlandı | PR #33 (#28), PR #74 |
| FR-14 | Stok minimumun üstüne çıkınca uyarının "Çözüldü" olması            | Tamamlandı | PR #74 (#13)         |
| FR-15 | Aynı ürün için ikinci açık uyarı üretilmemesi                      | Tamamlandı | PR #74 (#13)         |

#### Zimmet ve iade

| Kod   | Gereksinim                                                                              | Durum      | PR / Issue                 |
| ----- | --------------------------------------------------------------------------------------- | ---------- | -------------------------- |
| FR-16 | Personel ve sporcu kayıtlarının yönetimi                                                | Tamamlandı | PR #37 (#23), PR #83 (#52) |
| FR-17 | Miktar ve planlanan iade tarihiyle zimmet verme                                         | Tamamlandı | PR #38 (#24)               |
| FR-18 | Zimmette stoğun otomatik düşülmesi ve hareket kaydı                                     | Tamamlandı | PR #38 (#24)               |
| FR-19 | İadede miktar ve durumun (Sağlam/Hasarlı/Kayıp) kaydı, kısmi iade                       | Tamamlandı | PR #39 (#25)               |
| FR-20 | Sağlam iadenin stoğa eklenmesi, hasarlı iadede arıza kaydı açılması                     | Tamamlandı | PR #39 (#25), PR #40 (#16) |
| FR-21 | Süresi geçen zimmetlerin "Gecikmiş" olarak işaretlenmesi                                | Tamamlandı | PR #63, PR #64 (#26)       |
| FR-22 | Kişi bazında zimmet geçmişi                                                             | Tamamlandı | PR #65 (#27)               |
| BR-09 | Gecikmiş zimmeti olan kişiye yeni zimmet yapılamaz; yönetici istisna tanıyabilir (CR-1) | Tamamlandı | PR #88 (#84)               |

#### Saha yönetimi

| Kod   | Gereksinim                                                                    | Durum      | PR / Issue           |
| ----- | ----------------------------------------------------------------------------- | ---------- | -------------------- |
| FR-23 | Saha/tesis tanımlama (ad, tür, konum, kapasite, zemin tipi)                   | Tamamlandı | PR #41 (#17)         |
| FR-24 | Saha durumunun tutulması (Kullanıma Açık, Bakımda, Arızalı, Kullanıma Kapalı) | Tamamlandı | PR #41 (#17)         |
| FR-25 | Saha durumunun gerekçeyle değiştirilmesi ve geçmişin saklanması               | Tamamlandı | PR #41 (#17)         |
| FR-26 | Bakımda veya arızalı sahaların kullanıma uygun listelenmemesi                 | Tamamlandı | PR #41, PR #77 (#50) |

#### Bakım

| Kod   | Gereksinim                                                             | Durum      | PR / Issue     |
| ----- | ---------------------------------------------------------------------- | ---------- | -------------- |
| FR-27 | Bakım türü ve periyodu içeren bakım planı                              | Tamamlandı | PR #55 (#18)   |
| FR-28 | Sonraki bakım tarihinin otomatik hesaplanması                          | Tamamlandı | PR #55 (#18)   |
| FR-29 | Yapılan bakımın tarih, işlem, malzeme, süre ve notlarla kaydı          | Tamamlandı | PR #73 (#19)   |
| FR-30 | 3 gün kala "Bakım Yaklaşıyor", tarih geçince "Bakım Gecikti" uyarısı   | Tamamlandı | PR #75 (#20)   |
| FR-31 | Bakım geçmişinin tarih aralığı ve türe göre filtrelenmesi              | Tamamlandı | PR #73 (#19)   |
| FR-32 | Saha dışı tesisler ve seri numaralı ekipmanlar için bakım/onarım kaydı | Tamamlandı | PR #73, PR #81 |

#### Arıza ve onarım

| Kod   | Gereksinim                                                            | Durum      | PR / Issue                 |
| ----- | --------------------------------------------------------------------- | ---------- | -------------------------- |
| FR-33 | Her rolün ekipman veya saha için arıza bildirimi oluşturması          | Tamamlandı | PR #76 (#21)               |
| FR-34 | Açık → İncelemede → Onarımda → Çözüldü / Hurda durum akışı            | Tamamlandı | PR #76 (#21)               |
| FR-35 | Arızalı miktarın kullanılabilir stoktan ayrılması ve zimmetlenememesi | Tamamlandı | PR #76 (#22)               |
| FR-36 | Onarımda stoğa geri alma, hurda kararında stoktan düşme (CR-4)        | Tamamlandı | PR #76 (#22), PR #91 (#87) |
| FR-37 | Arızalı ve kullanılamaz ekipmanların güncel listesi (CR-2)            | Tamamlandı | PR #89 (#85)               |

#### Dashboard ve denetim

| Kod   | Gereksinim                                               | Durum      | PR / Issue                 |
| ----- | -------------------------------------------------------- | ---------- | -------------------------- |
| FR-38 | Dashboard'da altı gösterge                               | Tamamlandı | PR #33 (#28)               |
| FR-42 | Kritik işlemlerin denetim kaydı olarak saklanması (CR-3) | Tamamlandı | PR #90 (#86), PR #98 (#94) |

> **CR (14.12):** Kapsam Onay Dokümanında BR-09, FR-36, FR-37 ve FR-42 sonraki sürüme bırakılmıştı. MATRİS 14.12.2026'daki ilk toplantıda bu ertelemeyi kabul etmedi. Bu dört madde CR-1–CR-4 olarak MVP'ye alındı ve aynı gün `main` dalına birleştirildi (PR #88–#91). Ayrıntılar: [Müşteri toplantıları ve değişiklik talepleri](#toplantilar).

#### MVP dışında olup tamamlananlar

Kapsam Onay Dokümanında sonraki sürüme bırakılan bazı maddeler teslimden önce tamamlandı:

| Kod              | Gereksinim                                                                    | Durum      | PR / Issue     |
| ---------------- | ----------------------------------------------------------------------------- | ---------- | -------------- |
| FR-39            | Stok durumu, stok hareketleri, bakım ve zimmet raporları                      | Tamamlandı | PR #100 (#96)  |
| FR-40            | Raporların tarih aralığı, kategori, saha ve kişi filtreleriyle çalıştırılması | Tamamlandı | PR #100 (#96)  |
| FR-41            | Raporların PDF ve Excel (.xlsx) olarak dışa aktarılması                       | Tamamlandı | PR #100 (#96)  |
| FR-05 (1. kısım) | Kullanıcının kendi parolasını değiştirmesi                                    | Tamamlandı | PR #102 (#101) |

#### Ertelenen

| Kod              | Gereksinim                              | Gerekçe                                                                                                           |
| ---------------- | --------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| FR-05 (2. kısım) | E-posta bağlantısı ile parola sıfırlama | E-posta sunucusu kurulumu ve yapılandırması gerektirir. Şimdilik parolasını unutan kullanıcı yöneticiye başvurur. |

</details>

---

<a id="yenilikler"></a>

## Proje 3 ile gelenler (Yenilikler)

Proje 2'nin stok, zimmet, saha, bakım ve arıza modüllerine Proje 3 ile eklenenler. Görüntüler, 08.01.2027 tarihli demo verisiyle alınmıştır; kişiler kurgusaldır.

### Üye rolü ve kayıt

Ziyaretçi, giriş ekranındaki **Hesap oluştur** ile kendi üye hesabını açar. KVKK Aydınlatma Metni'ni okuduğunu işaretlemeden kayıt tamamlanmaz. Ayrıntı: [Üye paneli](#üye-paneli).

![Üye kaydı ve KVKK onayı](docs/images/screenshots/37-uye-kayit-kvkk.png)

### Randevu al

Üye, haftalık takvimde boş bir saate basarak randevu alır; dolu, kapalı ve geçmiş saatler ayrı görünür. Ayrıntı: [Randevular](#randevular).

![Randevu Al - haftalık takvim](docs/images/screenshots/33-randevu-al.png)

### Ekipman talebi ve otomatik zimmet

Üye, randevu alırken raket veya top ister. Stokta varsa zimmet kendiliğinden oluşur, yoksa talep Depo Sorumlusunun kararını bekler. Ayrıntı: [Ekipman talepleri](#ekipman-talepleri).

![Randevuda ekipman isteme](docs/images/screenshots/54-randevu-ekipman.png)

![Ekipman Talepleri](docs/images/screenshots/38-ekipman-talepleri.png)

### QR ile geçiş

Üye kapıdaki kodu telefonuyla okutur (**QR Okut**) ya da kendi kodunu kapı kamerasına gösterir (**QR Oluştur**). **Kapı Okuyucu**, görevliye üyenin fotoğrafını ve maskeli telefonunu gösterir. Ayrıntı: [QR ile giriş-çıkış](#qr-ile-giriş-çıkış).

<img src="docs/images/screenshots/39-qr-okut.png" alt="QR Okut" width="260">
<img src="docs/images/screenshots/40-qr-olustur.png" alt="QR Oluştur" width="260">

![Kapı Okuyucu - üye fotoğrafı (üretilmiş avatar)](docs/images/screenshots/41-kapi-okuyucu.png)

### Giriş bildirimi ve Giriş geçmişim

Her kabul edilen girişte üyeye bildirim gider. Üye, son 48 saatteki giriş ve çıkışlarını **Giriş geçmişim** kartında görür. Ayrıntı: [Bildirimler](#bildirimler).

<img src="docs/images/screenshots/55-bildirimlerim.png" alt="Bildirimlerim - giriş bildirimi" width="260">
<img src="docs/images/screenshots/42-giris-gecmisim.png" alt="Giriş geçmişim" width="260">

### Abonelikler ve plan kartları

Planlar kart olarak tanımlanır; örneğin demo verisinde Sınırsız Aylık 1.000 TL, Paket 8 Saat 600 TL, Sabit Saat 800 TL'dir. Üyeye yüzde indirim, özel fiyat ve ayrı bir yenileme fiyatı verilebilir. Ayrıntı: [Abonelikler](#abonelikler) ve [Abonelik planları](#abonelik-planları).

![Abonelik Planları](docs/images/screenshots/43-abonelik-planlari.png)

### Ödemeler sayfası

Tesiste alınan ödemeler tek ekrandan kaydedilir; bugün ve bu ay alınan tutar, kalan alacak ve geciken abonelikler üstte görünür. Ayrıntı: [Ödemeler](#ödemeler).

![Ödemeler](docs/images/screenshots/34-odemeler.png)

### Dönem yenileme

Abonelik bitmeden 5 gün önce yenileme açılır, bittikten sonra 5 gün ek süre vardır. Üye tek düğmeyle yeni dönemi açar. Ayrıntı: [Yenileme ve ek süre](#yenileme-ve-ek-süre).

![Aboneliği Yenile](docs/images/screenshots/44-abonelik-yenile.png)

### Kapanışlar ve otomatik erteleme

Bir alan belirli saatlerde kapatılınca o aralıktaki randevular ertelenir ve etkilenen üyelere 1 saat telafi hakkı tanınır. Ayrıntı: [Kapanışlar ve erteleme](#kapanışlar-ve-erteleme).

![Kapanışlar](docs/images/screenshots/45-kapanislar.png)

### Soyunma odası arızası

Küçük arızada oda açık kalır, büyük arızada kapanır; gerekirse bağlı olduğu alan da gün sonuna kadar kapatılır. Ayrıntı: [Soyunma odaları](#soyunma-odaları).

![Soyunma odası arızası](docs/images/screenshots/46-soyunma-odasi-arizasi.png)

### Tahsilat raporu

Her ay nakit, kart ve havale ile alınan tutarı ve kalan alacağı gösterir; PDF veya Excel olarak iner. Ayrıntı: [Raporlar](#raporlar).

![Tahsilat raporu](docs/images/screenshots/47-tahsilat-raporu.png)

### KVKK hakları

Üye, **Verilerim** ekranından verilerini indirir ve silinmesini talep eder; Yönetici talebi **KVKK Talepleri** ekranında sonuçlandırır. Aydınlatma Metni herkese açıktır. Ayrıntı: [KVKK](#kvkk).

![Verilerim](docs/images/screenshots/49-verilerim.png)

![KVKK Talepleri](docs/images/screenshots/48-kvkk-talepleri.png)

### Kullanılmamış kaydı silme

Yönetici, yalnızca hiç kullanılmamış bir kaydı, adını yazarak silebilir; kullanılmış kayıtlar pasife alınır. Ayrıntı: [Güvenli silme](#güvenli-silme).

![Güvenli silme onayı](docs/images/screenshots/50-guvenli-silme.png)

### Türkçe tarih alanları

Tarih ve saat, tarayıcının dilinden bağımsız olarak GG.AA.YYYY ve 24 saat biçimindedir; elle yazılır veya Türkçe takvimden seçilir. Ayrıntı: [Türkçe tarih ve saat alanları](#türkçe-tarih-ve-saat-alanları).

![Türkçe takvim](docs/images/screenshots/51-turkce-tarih.png)

### Yüklenebilir uygulama

STETS, **Uygulamayı yükle** düğmesiyle telefona veya bilgisayara uygulama gibi yüklenir. Ayrıntı: [Yüklenebilir uygulama (PWA)](#yüklenebilir-uygulama-pwa).

<img src="docs/images/screenshots/52-uygulama-yukle-telefon.png" alt="Uygulamayı yükle" width="260">

### Bildirim merkezi

Üst çubuktaki zil okunmamış bildirimleri gösterir; bildirime basınca ilgili kayıt açılır. Ayrıntı: [Bildirimler](#bildirimler).

![Bildirimler](docs/images/screenshots/53-bildirimler.png)

### Dashboard ve Hızlı İşlemler

Her gösterge, saydığı kayıtların süzülmüş listesini açar. **Hızlı İşlemler** paneli her role kendi sık işlerini sunar. Ayrıntı: [Dashboard](#dashboard).

![Dashboard ve Hızlı İşlemler](docs/images/screenshots/02-dashboard-yonetici.png)

---

<a id="roller"></a>

## Roller ve yetkiler

Sistemde dört rol vardır: **Yönetici**, **Depo Sorumlusu**, **Teknik Personel** ve **Üye**. Ayrı bir resepsiyon rolü yoktur; danışma işlerini Teknik Personel yapar.

- Zimmet alan personel ve sporcular sistemde **kişi** olarak kayıtlıdır; giriş yapmazlar. Üye hesabı da bir kişi kaydına bağlıdır, böylece kiraladığı ekipman zimmet olarak izlenir.
- Üye hesabını ziyaretçi kendisi (giriş ekranındaki "Hesap oluştur") ya da Yönetici / Teknik Personel açar. Personel hesaplarını yalnızca Yönetici oluşturur (FR-04, BR-17).
- Üye yalnızca kendi kayıtlarını görür; personel ekranlarının ve uç noktalarının tamamı üyeye kapalıdır.
- Yetki kontrolü her uç noktada sunucu tarafında yapılır. Menü, rolün açamayacağı ekranları gizler; adres çubuğundan açılmaya çalışılırsa "Bu sayfaya erişim yetkiniz yok" ekranı gösterilir.

![Yetkisiz erişim ekranı](docs/images/screenshots/29-yetkisiz-erisim-403.png)

Kısaltmalar: **G** = görüntüleme, **İ** = işlem (ekleme, değiştirme), **-** = erişim yok.

| Ekran / işlem                                                  | Yönetici | Depo Sorumlusu | Teknik Personel |
| -------------------------------------------------------------- | -------- | -------------- | --------------- |
| Dashboard                                                      | G        | G              | G               |
| Stok Yönetimi: ürün listesi ve detay                           | G        | G, İ           | G               |
| Stok Yönetimi: stok girişi, çıkışı, düzeltme                   | -        | İ              | -               |
| Stok Yönetimi: Stok Hareketleri ve Kategoriler sekmeleri       | G        | G, İ           | -               |
| Zimmet / İade: kişiler                                         | G        | G, İ           | -               |
| Zimmet / İade: zimmet verme                                    | İ        | İ              | -               |
| Zimmet / İade: iade alma                                       | -        | İ              | -               |
| Zimmet / İade: gecikmiş zimmet için yönetici istisnası (BR-09) | İ        | -              | -               |
| Saha Yönetimi: liste, detay, durum geçmişi                     | G        | G              | G               |
| Saha Yönetimi: saha ekleme ve düzenleme                        | İ        | -              | -               |
| Saha Yönetimi: saha durumunu değiştirme                        | İ        | -              | İ               |
| Bakım & Onarım: bakım planları                                 | G        | -              | G, İ            |
| Bakım & Onarım: bakım kaydı ekleme                             | -        | -              | İ               |
| Arıza Takibi: arıza listesi ve arıza bildirme                  | G, İ     | G, İ           | G, İ            |
| Arıza Takibi: durum ilerletme ve hurda talebi                  | -        | -              | İ               |
| Arıza Takibi: hurda taleplerini görüntüleme                    | G        | G              | -               |
| Arıza Takibi: hurda talebini onaylama / reddetme               | -        | İ              | -               |
| Raporlar: Stok Durumu, Stok Hareketleri, Zimmetler             | G        | G              | -               |
| Raporlar: Bakım                                                | G        | -              | G               |
| Kullanıcı Yönetimi                                             | G, İ     | -              | -               |
| Denetim Kayıtları                                              | G        | -              | -               |
| Ayarlar (profil, parola değiştirme)                            | G, İ     | G, İ           | G, İ            |

**Proje 3 ekranları** (K = yalnızca kendi kaydı):

| Ekran / işlem                                           | Yönetici | Depo Sorumlusu | Teknik Personel | Üye |
| ------------------------------------------------------- | -------- | -------------- | --------------- | --- |
| Randevu alma ve iptal etme                              | İ        | -              | İ               | K   |
| Randevular listesi                                      | G        | -              | G               | -   |
| Kapanış ekleme (saha detayı)                            | İ        | -              | İ               | -   |
| Ekipman Talepleri: görüntüleme, reddetme, azami adetler | İ        | İ              | -               | -   |
| Ekipman Talepleri: onaylama                             | -        | İ              | -               | -   |
| QR Kapıları: kapı kodları, Kapı Okuyucu, erişim QR'ı    | İ        | -              | İ               | -   |
| QR Okut / QR Oluştur                                    | -        | -              | -               | K   |
| Üyeler: liste, ekleme, düzenleme                        | İ        | -              | İ               | -   |
| Abonelikler: tanımlama, fiyat ve indirim, not           | İ        | -              | İ               | -   |
| Abonelik yenileme                                       | İ        | -              | İ               | K   |
| Aboneliği erken kapatma                                 | İ        | -              | -               | -   |
| Abonelik Planları                                       | İ        | -              | İ               | -   |
| Ödemeler: ödeme kaydetme                                | İ        | -              | İ               | -   |
| Ödemeler: düzeltme                                      | İ        | -              | -               | -   |
| Raporlar: Randevular, Abonelikler, Tahsilat             | G        | -              | G               | -   |
| Aboneliğim, Bildirimlerim, Verilerim                    | -        | -              | -               | K   |
| KVKK Talepleri, KVKK Bilgileri                          | İ        | -              | -               | -   |
| Güvenli silme (hiç kullanılmamış kayıt)                 | İ        | -              | -               | -   |

---

<a id="ozellikler"></a>

## Özellikler

Ekran adları uygulamanın sol menüsündeki adlarla aynıdır.

### Randevular

- Üye, **Randevu Al** ekranında branşı, alanı ve boş saati seçer; randevu 1 saattir ve en fazla 14 gün sonrasına alınır. Haftalık tabloda dolu, kapalı ve geçmiş saatler ayrı görünür, başka üyelerin adı görünmez.
- Yönetici ve Teknik Personel **Üye İçin Randevu** ile üye adına randevu alır; ekranda üyenin telefonu, aboneliği ve kalan saatleri gösterilir.
- Aynı alan ve saat iki kişiye verilemez; kural veritabanı düzeyinde de korunur.
- Durumlar: Aktif, Tamamlandı, Gelmedi, İptal, Ertelendi.

### QR ile giriş-çıkış

- QR açık alanlarda (ör. tenis kortu, havuz, fitness) üye kapıdaki kodu telefonuyla okutur (**QR Okut**) ya da ekranında 30 saniyede bir yenilenen kodu kapı kamerasına gösterir (**QR Oluştur**).
- Kortlara randevuyla, havuz ve fitness gibi açık alanlara geçerli sınırsız abonelikle girilir.
- **QR Kapıları** ekranında giriş ve çıkış kodları oluşturulur, yenilenir ve PDF olarak yazdırılır. **Kapı Okuyucu** sayfası, dizüstü kamerasıyla turnikeyi temsil eder. Telefonu olmayan üye için süreli **erişim QR'ı** hazırlanır.
- Üye isterse **Verilerim** ekranından fotoğraf ekler (personel de **Üyeler → Düzenle** ile ekleyebilir). Her yüklemede üyenin onayı istenir ve kaydedilir. Kapı Okuyucu'da görevli, üyenin fotoğrafını, adını ve maskeli telefonunu görür; Depo Sorumlusu fotoğrafları göremez. Fotoğrafı olmayan üyede baş harfler görünür.
- Gelinmeyen randevu kendiliğinden "Gelmedi" olur. QR kapısı olmayan alanlarda randevu, saati bitince "Tamamlandı" sayılır.

![QR Kapıları](docs/images/screenshots/36-qr-kapilari.png)

### Ekipman talepleri

- Randevu alınırken alan türüne göre izin verilen ekipman, azami adede kadar istenebilir ve Depo'ya not yazılabilir.
- Stokta varsa talep hemen zimmete dönüşür; yoksa Depo Sorumlusunun kararını bekler. Randevu iptal edilir veya ertelenirse talep kapanır ve kullanılmamış ekipman stoğa döner.

### Kapanışlar ve erteleme

- Yönetici veya Teknik Personel, saha detayındaki **Kapanışlar** sekmesinden bir zaman aralığını gerekçesiyle kapatır.
- O aralıktaki randevular "Ertelendi" olur; her üyeye 1 saat telafi hakkı ve aynı saatte boş alanları öneren bir bildirim gider.

### Soyunma odaları

- Soyunma odası, duş ve ortak alanlar bir spor alanına bağlanır ve o alanın detayında görünür.
- Küçük arızada oda açık kalır, büyük arızada kapanır. Aynı alanın açık başka odası varsa ilgililere bildirilir; yoksa alan gün sonuna kadar kapanır ve randevular ertelenir.

### Abonelikler

- Üç tür vardır: **Sınırsız**, **Paket** (saat hakkı, her randevu 1 saat düşer) ve **Sabit Saat** (her hafta aynı gün ve saat; dönemin bütün randevuları tek seferde oluşur, bir saat bile doluysa hiçbiri oluşmaz).
- Abonelik Ayrıntısı ekranında dönem, fiyat, ödemeler, saat hareketleri, personel notları ve geçmiş bir aradadır. Üye, personel notlarını görmez.

### Abonelik planları

- Planlar kart olarak tanımlanır: tür, süre, fiyat, açıklama, satış tarihleri ve sıra. Kampanya planı yalnızca belirlenen tarihlerde satılır.
- Abonelik tanımlanırken plan fiyatına yüzde indirim veya özel fiyat, sonraki dönem için ayrı bir yenileme fiyatı verilebilir.

### Ödemeler

- Online ödeme yoktur; tesiste alınan nakit, kart ve havale kaydedilir. Kısmi ödeme yapılabilir, kalan tutar hesaplanır.
- Ödeme silinmez; Yönetici gerekçe yazarak düzeltme kaydı ekler.
- **Ödemeler** ekranı bugün ve bu ay alınan tutarı, kalan alacağı ve geciken abonelikleri gösterir; liste PDF veya Excel olarak indirilir. Kutusuna sığmayan tutar kısalır ("339 Bin TL"), tam tutar ipucunda görünür.

### Yenileme ve ek süre

- Bitişe 5 gün kala üyeye bildirim gider ve yenileme açılır. Üye **Aboneliği Yenile** ile, personel Abonelik Ayrıntısı'ndaki **Yenile** ile aynı kurallarla yeni dönemi oluşturur.
- Bitişten sonra 5 gün ek süre vardır; yenilenmeyen abonelik kendiliğinden kapanır.

### Üye paneli

- **Randevularım:** yaklaşan ve geçmiş randevular, iptal. **Aboneliğim:** dönem, kalan saat, telafi hakkı, ödemeler, yenileme ve geçmiş. **Verilerim:** kişisel verileri indirme ve silme talebi.

![Aboneliğim](docs/images/screenshots/35-aboneligim.png)

### Bildirimler

- Üst çubuktaki zil okunmamış bildirimleri gösterir; üyede aynı liste **Bildirimlerim** ekranındadır. Erteleme, iptal, ödeme, yenileme ve ekipman kararları bildirim üretir.
- Her kabul edilen girişte üyeye bildirim gider; üye son 48 saatteki giriş ve çıkışlarını **Randevularım** ekranındaki **Giriş geçmişim** kartında görür. Hesabını başkası kullanırsa hemen fark eder.
- Bildirimler yalnızca sistem içindedir; e-posta veya SMS gönderilmez.

### Yüklenebilir uygulama (PWA)

- STETS, giriş ekranındaki **Uygulamayı yükle** düğmesiyle (iPhone'da Paylaş → Ana Ekrana Ekle) telefona veya bilgisayara uygulama gibi yüklenir. Yükleme için HTTPS veya `localhost` gerekir.
- Çevrim dışıyken yalnızca arayüz açılır; veriler cihazda saklanmaz.

### Türkçe tarih ve saat alanları

- Tarih ve saat alanları, tarayıcının dilinden bağımsız olarak GG.AA.YYYY ve 24 saat biçimindedir; elle yazılabilir veya Türkçe takvimden seçilir.

### Stok Yönetimi

- Ürünler adetli veya seri numaralı olarak tanımlanır: ad, kategori, birim, minimum stok. Kullanılmış ürünler silinmez, pasife alınır; hiç kullanılmamış ürünü Yönetici silebilir.
- Stok girişi, çıkışı ve düzeltmesi tarih, miktar, kullanıcı ve açıklamayla hareket kaydı olarak saklanır.
- Stok miktarı hiçbir durumda eksiye düşemez; stoktan fazla çıkış reddedilir (BR-01).
- Minimum stok 0 veya pozitif bir tam sayıdır. Stok minimuma eşit ya da altında olduğunda "Düşük Stok" uyarısı açılır (BR-02). Bir ürün için aynı anda yalnızca bir açık uyarı olur (BR-03); stok minimumun üstüne çıkınca uyarı kendiliğinden kapanır.
- Liste ad, kategori ve stok durumuna göre aranır ve filtrelenir.
- Stok hareketleri silinemez; hata yalnızca yeni bir düzeltme kaydıyla giderilir (BR-15).

![Ürün listesi](docs/images/screenshots/05-urunler.png)

![Ürün detayı ve stok girişi](docs/images/screenshots/06-urun-detay-stok-girisi.png)

![Stok hareketleri](docs/images/screenshots/07-stok-hareketleri.png)

![Kategoriler](docs/images/screenshots/08-kategoriler.png)

### Zimmet / İade

- Personel ve sporcular ad, tür, birim/takım ve iletişim bilgileriyle kişi olarak kaydedilir; türe ve takıma göre filtrelenir.
- Zimmet miktarı depodaki kullanılabilir stoktan fazla olamaz (BR-04). Seri numaralı bir ekipman aynı anda yalnızca bir kişide olabilir (BR-05).
- Planlanan iade tarihi zimmet tarihinden önce olamaz; tarih verilmezse süre 30 gündür (BR-06).
- İade kısmi veya tam olabilir; toplam iade zimmet miktarını aşamaz, tamamı dönünce zimmet "Kapandı" olur (BR-07).
- Sağlam iade stoğa eklenir. Hasarlı iade stoğa eklenmez ve otomatik arıza kaydı açar; kayıp ekipman stoktan kalıcı olarak düşmüş sayılır (BR-08).
- Gecikmiş zimmeti olan kişiye yeni zimmet verilmez; Yönetici gerekçe yazarak tek kullanımlık bir istisna tanıyabilir (BR-09).

![Zimmet / İade - kişiler](docs/images/screenshots/09-zimmet-kisiler.png)

![Kişi ekleme penceresi](docs/images/screenshots/10-kisi-ekle-modal.png)

![Zimmet verme](docs/images/screenshots/11-zimmet-ver.png)

![Aktif zimmetler ve gecikmiş zimmetler](docs/images/screenshots/12-aktif-zimmetler-gecikmis.png)

![İade alma](docs/images/screenshots/13-iade-al.png)

![Yönetici istisnası](docs/images/screenshots/14-yonetici-istisnasi.png)

### Saha Yönetimi

- Sahalar ve tesisler ad, tür, konum, kapasite ve zemin tipiyle tanımlanır. Saha tanımlamayı yalnızca Yönetici yapar (BR-17).
- Her sahanın bir durumu vardır: Kullanıma Açık, Bakımda, Arızalı, Kullanıma Kapalı.
- Durum, gerekçe yazılarak değiştirilir ve her değişiklik durum geçmişinde saklanır.
- Bakımda veya arızalı bir saha, ilgili bakım kaydı girilmeden ya da açık arızası kapanmadan "Kullanıma Açık" yapılamaz (BR-12).
- "Yalnız kullanıma uygun sahalar" filtresi bakımda ve arızalı sahaları listeden çıkarır.

![Saha yönetimi](docs/images/screenshots/15-saha-yonetimi.png)

![Saha detayı](docs/images/screenshots/16-saha-detay.png)

![Saha durumunu değiştirme ve BR-12 kontrolü](docs/images/screenshots/17-saha-durum-degistir-br12.png)

### Bakım & Onarım

- Teknik Personel bakım türü ve periyodu içeren bakım planları oluşturur. Bakım türleri alan türüne göre değişir (ör. çim alanda biçme, havuzda su analizi, soyunma odasında hijyen).
- Periyot 1 ile 365 gün arasındadır; sonraki bakım tarihi = son bakım tarihi + periyot (BR-11).
- Yapılan bakım tarih, işlem, kullanılan malzeme, süre ve notlarla kaydedilir. Kayıt tarihi gelecekte olamaz; kayıt ya bir sahaya ya bir ekipmana bağlanır, ikisine birden bağlanamaz (BR-13).
- Seri numaralı ekipmanlar için de bakım/onarım kaydı girilebilir.
- Bakım geçmişi tarih aralığı ve bakım türüne göre filtrelenir. Bakım kayıtları silinemez (BR-15).

![Bakım planları](docs/images/screenshots/18-bakim-planlari.png)

![Bakım kaydı ekleme](docs/images/screenshots/19-bakim-kaydi-ekle.png)

### Arıza Takibi

- Her rol ekipman veya saha için açıklama, önem derecesi ve etkilenen miktarla arıza bildirebilir.
- Arıza kaydı Açık → İncelemede → Onarımda → Çözüldü akışını izler; durumu yalnızca Teknik Personel ilerletir.
- Arızalı miktar kullanılabilir stoktan ayrılır ve zimmetlenemez (BR-10). Onarım tamamlanınca ekipman stoğa geri döner.
- Teknik Personel hurda talebi gönderir; talebi yalnızca Depo Sorumlusu onaylar veya reddeder (SRS v2.0, P3-L4). Yönetici talepleri yalnızca görüntüler. Onaylanan miktar stoktan düşülür.
- Hurda kararı verilmiş arıza kaydı yeniden açılamaz (BR-14).
- "Kullanılamaz Ekipmanlar" kartı arızalı ve kullanılamaz ekipmanların güncel listesini gösterir.

![Arıza takibi](docs/images/screenshots/20-ariza-takibi.png)

![Arıza detayı](docs/images/screenshots/21-ariza-detay.png)

![Kullanılamaz ekipmanlar](docs/images/screenshots/22-kullanilamaz-ekipmanlar.png)

![Hurda talepleri](docs/images/screenshots/23-hurda-talepleri.png)

### Dashboard

- Genel Bakış ekranında her personel rolü Toplam Ürün, Düşük Stok ve Açık Arıza göstergelerini görür. Aktif Zimmet ve Gecikmiş İade Yönetici ile Depo Sorumlusuna, Yaklaşan Bakım Yönetici ile Teknik Personele gösterilir.
- Yönetici ve Teknik Personel ayrıca Bugünkü Randevular, Şu An İçeride, Ödeme Bekleyen Abonelikler, Bugün Alınan, Geciken Ödeme ve Ertelenen Randevular göstergelerini; Yönetici ve Depo Sorumlusu Bekleyen Ekipman Talepleri göstergesini görür.
- Her gösterge bir bağlantıdır: saydığı kayıtların listesini süzülmüş olarak açar. Bir rol, açamadığı sayfanın göstergesini görmez.
- **Hızlı İşlemler** paneli, role göre 5–6 düğmeyle sık yapılan işleri başlatır (ör. Yeni Üye, Ödeme Kaydet, Zimmet Ver, Hurda Talepleri).
- "Son Bildirimler" kartı, rolün görebildiği açık uyarıları (düşük stok, gecikmiş iade, yaklaşan ve geciken bakım) gösterir; satıra basınca ilgili kayıt açılır.
- Göstergeler her 60 saniyede bir yenilenir.
- Gecikmiş zimmet ve bakım kontrolleri her gün otomatik çalışır; uygulama başlarken de bir kez çalıştırılır.

![Dashboard - Depo Sorumlusu](docs/images/screenshots/03-dashboard-depo.png)

![Dashboard - Teknik Personel](docs/images/screenshots/04-dashboard-teknik.png)

### Raporlar

- Yedi rapor türü vardır: Stok Durumu, Stok Hareketleri, Zimmetler, Bakım, Randevular, Abonelikler, Tahsilat. Her rol yalnızca kendi rapor türlerini görür.
- **Tahsilat**, her ay için nakit, kart ve havale toplamını ve o ay başlayan açık aboneliklerin kalan alacağını gösterir.
- Filtreler: tarih aralığı, kategori, ürün, stok durumu, hareket türü, kişi, zimmet durumu, saha (rapor türüne göre).
- "PDF indir" ve "Excel indir", seçili filtrelere uyan tüm satırları dosya olarak indirir.
- "Yazdır" açık raporu menü ve filtreler olmadan yazdırır.
- Raporlar salt okunurdur; hiçbir kaydı değiştirmez.

![Raporlar - stok durumu](docs/images/screenshots/24-raporlar-stok.png)

![Raporlar - PDF ve Excel](docs/images/screenshots/25-raporlar-pdf-excel.png)

### Denetim Kayıtları

- Giriş, stok, zimmet ve durum değişikliği gibi kritik işlemler denetim kaydı olarak saklanır.
- Kayıtlar işlem türü, kullanıcı ve tarih aralığına göre filtrelenir.
- Ekranı yalnızca Yönetici açar; kayıtlar değiştirilemez ve silinemez.

![Denetim kayıtları](docs/images/screenshots/26-denetim-kayitlari.png)

### Kullanıcı Yönetimi

- Yönetici kullanıcı oluşturur, rol atar ve bilgileri düzenler. Bu işlemleri yalnızca Yönetici yapar (BR-17).
- Kullanılmış hesaplar silinmez, pasife alınır; hiç kullanılmamış hesabı Yönetici silebilir. Pasif kullanıcı giriş yapamaz ve açık oturumu bir sonraki istekte sona erer (BR-16).
- Yönetici kendi hesabını pasife alamaz.
- Liste ada ve role göre aranır. Pasif hesaplar varsayılan olarak gizlidir; "Pasifleri göster" ile görünür.

![Kullanıcı yönetimi](docs/images/screenshots/27-kullanici-yonetimi.png)

### Ayarlar

- Profil kartı ad, e-posta ve rol bilgisini gösterir.
- Her kullanıcı mevcut parolasını girerek kendi parolasını değiştirir (FR-05, 1. kısım).
- "Sistem Kuralları" kartı oturum süresini, kilitleme kuralını ve bildirim kapsamını gösterir.
- "Hakkında" kartı uygulama sürümünü gösterir.
- "KVKK Bilgileri" kartında Yönetici, aydınlatma metninde görünen veri sorumlusunu düzenler.

![Ayarlar](docs/images/screenshots/28-ayarlar.png)

### KVKK

- `/kvkk` (Aydınlatma Metni) ve `/gizlilik` (Gizlilik Politikası) sayfaları oturum gerektirmez. Metinler örnektir; tesis tarafından gözden geçirilmelidir.
- Kayıt olan ziyaretçi metni okuduğunu işaretler; personelin açtığı hesapta metin ilk girişte gösterilir. Tarih ve metin sürümü saklanır. Metin değişince `backend/app/core/privacy.py` içindeki `NOTICE_VERSION` artırılır ve üyelere yeniden gösterilir.
- Üye, **Verilerim** ekranından verilerini PDF veya JSON olarak indirir ve silinmesini talep eder.
- Yönetici, **KVKK Talepleri** ekranında talebi onaylar veya gerekçeyle reddeder. Onaylanan üye silinmez, anonimleştirilir: ad "Silinmiş Üye #no" olur, telefon ve e-posta silinir, hesap ve abonelikler kapanır, gelecek randevular serbest kalır; geçmiş kayıtlar kalır. Açık zimmet varken onaylanamaz.
- Depo Sorumlusu, üye telefonlarını maskeli görür (0532 \*\*\* \*\* 12); açık numara yalnızca açık zimmetin ayrıntısındadır.

### Güvenli silme

Yalnızca Yönetici ve yalnızca **hiç kullanılmamış** kayıt silinebilir: abonelik planı, kullanıcı / üye hesabı, saha, kategori, ürün, QR kapısı, başlamamış ve randevu ertelememiş kapanış, bakım planı. Başka bir tabloda, denetim günlüğünde veya bildirimlerde izi olan kayıt kullanılmış sayılır; sunucu 409 döner ve kayıt pasife alınır. Silinen kaydın kopyası denetim günlüğünde kalır. Ödeme, not, denetim, randevu, geçiş, zimmet ve geçmiş kayıtları silinemez.

---

<a id="is-surecleri"></a>

## İş süreçleri

**S1 - Stok ve zimmet.** Depo Sorumlusu ürünleri tanımlar ve stok girişi yapar. Bir kişiye zimmet verildiğinde stok aynı işlemde düşer ve hareket kaydı oluşur. Kişi ekipmanı kısmen veya tamamen iade eder; sağlam iade stoğa döner. Planlanan iade tarihi geçen zimmet her gün otomatik olarak "Gecikmiş" işaretlenir ve uyarı açılır. Gecikmiş zimmeti olan kişiye yeni zimmet ancak Yönetici istisnasıyla verilir.

**S2 - Arıza ve onarım.** Hasarlı iade otomatik bir arıza kaydı açar; arıza herhangi bir rol tarafından elle de bildirilebilir. Arızalı miktar kullanılabilir stoktan ayrılır. Teknik Personel arızayı inceler, onarıma alır ve çözüldüğünde kapatır; ekipman stoğa geri döner. Onarılamayan ekipman için hurda talebi açılır; Depo Sorumlusu onaylarsa miktar stoktan düşülür ve arıza bir daha açılamaz.

**S3 - Saha ve bakım.** Yönetici sahaları tanımlar. Teknik Personel periyodik bakım planları oluşturur; sistem sonraki bakım tarihini hesaplar, 3 gün kala "Bakım Yaklaşıyor", tarih geçince "Bakım Gecikti" uyarısı üretir. Yapılan bakım kaydedilince plan bir sonraki tarihe ilerler ve uyarı kapanır. Bakımda veya arızalı saha, bakım kaydı girilmeden ya da arıza kapanmadan kullanıma açılamaz.

**S4 - Yönetim ve izleme.** Yönetici kullanıcıları oluşturur ve rollerini belirler. Her kullanıcı giriş yaptığında rolüne uygun dashboard'u ve açık uyarıları görür. Yönetici raporları ve denetim kayıtlarını inceler.

**S5 - Randevu ve giriş.** Üye boş saati seçer, isterse ekipman ekler. Zamanı gelince QR ile girer ve çıkar; ekipman zimmetini Depo Sorumlusu iade alır. Alan kapanırsa randevu ertelenir ve telafi hakkı tanımlanır.

**S6 - Abonelik ve ödeme.** Teknik Personel planı seçip aboneliği tanımlar ve ödemeyi kaydeder. Bitişe 5 gün kala yenileme açılır; yeni dönem ödeme bekler.

**Proje 3 iş kuralları:**

| Konu                    | Kural                                                                                                                                     |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| Randevu zamanı          | Saat başında başlar, 1 saat sürer, alanın çalışma saatleri içindedir, en fazla 14 gün sonrasına alınır                                    |
| Telefon                 | Randevu alacak üyenin kayıtlı telefonu olmalıdır                                                                                          |
| İptal                   | Üye başlangıca 6 saatten fazla kala iptal ederse saat hakkı geri verilir; daha geç iptalde verilmez. Personel iptalinde her zaman verilir |
| Giriş                   | Başlangıçtan en erken 30 dakika önce. İçerideki üye çıkış yapmadan yeniden giremez (anti-passback)                                        |
| Gecikmiş zimmet (BR-09) | Gecikmiş iadesi olan üye randevu alamaz; Yönetici gerekçeyle tek kullanımlık istisna tanıyabilir                                          |
| Saat hakkı              | Saat düşülecekse önce telafi hakkı, sonra önce bitecek paket kullanılır. Sınırsız abonelikte saat düşmez                                  |
| Aylık dönem             | Gelecek ayın aynı gününden bir gün önce biter (02.01 → 01.02), 30 günden kısa olmaz (01.02 → 02.03)                                       |
| Ek süre                 | Bitişten sonra 5 gün; ardından abonelik kapanır ve yeni kayıt gerekir                                                                     |
| Ödeme gecikmesi         | Borcu olan abonelik, başlangıcından 3 gün geçince "Gecikti" olur                                                                          |
| Yenileme                | Dönem ertesi günden başlar; yenileme fiyatı bir kez kullanılır, yoksa planın güncel fiyatı geçerlidir. Kalan paket saati devretmez        |

![Şekil 11 - S1-S4 iş akışı](docs/images/diagrams/d11-is-akisi-s1-s4.png)

_Şekil 11 - S1-S4 iş akışı_

![Şekil 4 - Kullanım senaryosu (use case) diyagramı](docs/images/diagrams/d04-use-case.png)

_Şekil 4 - Kullanım senaryosu (use case) diyagramı_

![Şekil 5 - Zimmet verme sıralama diyagramı](docs/images/diagrams/d05-sequence-zimmet.png)

_Şekil 5 - Zimmet verme sıralama diyagramı_

![Şekil 6 - İade, arıza ve onarım sıralama diyagramı](docs/images/diagrams/d06-sequence-iade-ariza-onarim.png)

_Şekil 6 - İade, arıza ve onarım sıralama diyagramı_

![Şekil 7 - Bakım kaydı sıralama diyagramı](docs/images/diagrams/d07-sequence-bakim-kaydi.png)

_Şekil 7 - Bakım kaydı sıralama diyagramı_

![Şekil 8 - Hurda onayı sıralama diyagramı](docs/images/diagrams/d08-sequence-hurda-onayi.png)

_Şekil 8 - Hurda onayı sıralama diyagramı_

![Şekil 9 - Arıza kaydı durum diyagramı](docs/images/diagrams/d09-durum-ariza.png)

_Şekil 9 - Arıza kaydı durum diyagramı_

![Şekil 10 - Saha durum diyagramı](docs/images/diagrams/d10-durum-saha.png)

_Şekil 10 - Saha durum diyagramı_

---

<a id="teknoloji"></a>

## Teknoloji yığını

Teknoloji seçimi SRS'in 4. sayfasındaki React + Python + MySQL tercihini izler (Kapsam Onay Dokümanı, netleştirme maddesi 13).

| Katman     | Teknoloji                      | Sürüm                     | Neden                                                                  |
| ---------- | ------------------------------ | ------------------------- | ---------------------------------------------------------------------- |
| Arayüz     | React                          | 19.3.1                    | SRS'te belirtilen arayüz kütüphanesi                                   |
| Arayüz     | TypeScript                     | 6.0.3                     | Tür denetimi ile hataların derleme sırasında yakalanması               |
| Arayüz     | Vite                           | 8.4.2                     | Hızlı geliştirme sunucusu ve derleme                                   |
| Arayüz     | React Router                   | 8.5.3                     | Sayfa yönlendirme ve rol korumalı sayfalar                             |
| Arayüz     | TanStack Query                 | 5.108.7                   | Sunucu verisinin önbelleklenmesi ve yenilenmesi                        |
| Arayüz     | React Hook Form + Zod          | 7.93.0 / 4.6.7            | Form yönetimi ve doğrulama                                             |
| Arayüz     | Recharts                       | 3.11.3                    | Grafik bileşenleri                                                     |
| Sunucu     | Python                         | 3.12 ve üzeri             | SRS'te belirtilen dil                                                  |
| Sunucu     | FastAPI                        | 0.165.2                   | Hızlı REST API ve otomatik OpenAPI (Swagger) belgesi                   |
| Sunucu     | Pydantic / pydantic-settings   | 2.14.4 / 2.16.4           | İstek doğrulama ve `.env` ayarları                                     |
| Sunucu     | SQLAlchemy                     | 2.1.10                    | ORM; parametrik sorgular                                               |
| Sunucu     | Alembic                        | 1.20.1                    | Veritabanı şema geçişleri (migration)                                  |
| Sunucu     | APScheduler                    | 3.11.3                    | Günlük gecikme ve bakım kontrolleri                                    |
| Sunucu     | PyJWT / bcrypt                 | 2.15.1 / 5.1.0            | Oturum çerezi ve parola özeti                                          |
| Sunucu     | ReportLab / openpyxl           | 5.1.3 / 3.1.5             | PDF ve Excel rapor dosyaları                                           |
| Veritabanı | MySQL                          | 8.4                       | SRS'te belirtilen veritabanı; `utf8mb4_turkish_ci` ile Türkçe sıralama |
| Geliştirme | Docker Compose                 | v2                        | MySQL ve Mailpit'in yerelde çalıştırılması                             |
| Geliştirme | Mailpit                        | 1.34.1                    | Geliştirme ortamında e-posta yakalama                                  |
| Test       | pytest / httpx                 | 9.2.0 / 0.29.0            | Sunucu testleri                                                        |
| Test       | Vitest + React Testing Library | 5.1.2                     | Arayüz testleri                                                        |
| Kalite     | Ruff, ESLint, Prettier         | 0.17.6 / 10.16.0 / 3.10.2 | Lint ve biçimlendirme                                                  |
| CI         | GitHub Actions                 | -                         | Her PR'da otomatik denetim                                             |

Sürümler `backend/requirements*.txt` ve `frontend/package.json` dosyalarından alınmıştır.

---

<a id="mimari"></a>

## Mimari

- **Katmanlı yapı.** Sunucu tarafında her modül aynı katmanlara ayrılır: `router.py` (HTTP uç noktaları), `service.py` (iş kuralları), `repository.py` (veritabanı sorguları), `schemas.py` (istek/yanıt modelleri), `models.py` (tablolar).
- **Modüller arası iletişim.** Modüller birbirinin tablolarına doğrudan erişmez; yalnızca birbirinin service fonksiyonlarını çağırır. Örneğin zimmet modülü stoğu, envanter modülünün service fonksiyonuyla düşer. Bu kural `backend/tests/core/test_import_graph.py` ile her test çalıştırmasında denetlenir.
- **Tek işlem (transaction).** Her işlem tek bir veritabanı işleminde yapılır: zimmet, stok düşümü, hareket kaydı, uyarı ve denetim kaydı birlikte kaydedilir ya da hiçbiri kaydedilmez.
- **Zamanlayıcı.** Zamanlanmış işler (gecikmiş zimmetler, bakım uyarıları, biten randevular, abonelik bildirimleri ve kapanışı) API süreci içinde APScheduler ile Europe/Istanbul saatine göre çalışır ve uygulama başlarken bir kez daha çalıştırılır. Bu nedenle API **tek süreç** (tek worker) olarak çalıştırılmalıdır.
- **Oturum.** Giriş başarılı olunca JWT, `stets_session` adlı httpOnly çerezde saklanır. Her istek oturumu 30 dakika uzatır.
- **Geliştirme proxy'si.** Vite geliştirme sunucusu (5173) `/api` isteklerini `http://127.0.0.1:8000` adresine yönlendirir; tarayıcı yalnızca tek bir adresle konuşur.

![Şekil 1 - Sistem mimarisi](docs/images/diagrams/d01-mimari.png)

_Şekil 1 - Sistem mimarisi_

![Şekil 2 - Modüller ve bağımlılıkları](docs/images/diagrams/d02-moduller.png)

_Şekil 2 - Modüller ve bağımlılıkları_

![Şekil 3 - ER diyagramı](docs/images/diagrams/d03-er-diyagrami.png)

_Şekil 3 - ER diyagramı_

---

<a id="klasor-yapisi"></a>

## Klasör yapısı

```text
Stets/
├── .github/workflows/ci.yml     CI iş akışı (sunucu ve arayüz denetimleri)
├── backend/                     Python / FastAPI sunucusu
│   ├── app/
│   │   ├── core/                Ortak altyapı: ayarlar, veritabanı, güvenlik, RBAC, uyarılar, denetim, zamanlayıcı
│   │   ├── models/              Tüm tabloların tek yerden yüklenmesi
│   │   ├── modules/             İş modülleri: auth, users, inventory, assignments, facilities, reservations, subscriptions, access, privacy, reports ...
│   │   ├── demo/                Sunum için demo verisi (python -m app.demo)
│   │   ├── seed.py              Roller, demo kullanıcıları ve kategoriler (python -m app.seed)
│   │   └── main.py              Uygulama girişi, modüllerin ve zamanlayıcının kaydı
│   ├── migrations/              Alembic şema geçişleri (0001-0008)
│   ├── tests/                   pytest testleri (modül başına bir klasör + integration)
│   ├── alembic.ini              Alembic ayarı
│   ├── pyproject.toml           Ruff ve pytest ayarları
│   ├── requirements.txt         Çalışma bağımlılıkları
│   └── requirements-dev.txt     Geliştirme ve test bağımlılıkları
├── frontend/                    React / TypeScript arayüzü
│   ├── src/
│   │   ├── app/                 Kabuk: yönlendirme, menü, üst çubuk, oturum ve rol korumaları
│   │   ├── features/            Ekranlar: her modül için bir klasör (ör. reservations, subscriptions, access, members, privacy)
│   │   ├── shared/              Ortak UI bileşenleri, API istemcisi, Türkçe etiketler, yetki tablosu
│   │   └── test/                Test yardımcıları
│   ├── package.json             Bağımlılıklar ve npm komutları
│   └── vite.config.ts           Vite ayarı ve /api proxy'si
├── docker/mysql/init/           MySQL ilk açılışta test veritabanını oluşturan betik
├── docs/proje3/KAPSAM.md              Proje 3 onaylı kapsamı ve işleri
├── docs/DEPLOY.md                     Railway dağıtım rehberi
├── docs/images/                 README ekran görüntüleri ve diyagramları
├── scripts/                     Yedekleme ve geri yükleme betikleri (backup-db.sh, restore-db.sh)
├── scripts/windows/             Windows yardımcı betikleri (setup/start/update/reset-demo/backup-db/restore-db)
├── docker-compose.yml           MySQL 8.4 ve Mailpit servisleri
├── .env.example                 Ortam değişkenleri şablonu
└── README.md                    Bu belge
```

---

<a id="kurulum"></a>

## Kurulum

Komutlar aksi belirtilmedikçe deponun kök klasöründe (`Stets`) çalıştırılır. Windows'ta PowerShell ve cmd'nin farklı olduğu yerlerde iki komut da verilmiştir.

> **Çevrimiçi demo:** Depo kökündeki `Dockerfile` ile Railway üzerine geçici bir herkese açık demo
> kurulabilir. Adım adım anlatım [docs/DEPLOY.md](docs/DEPLOY.md) dosyasındadır.

### Hızlı başlangıç (Windows)

Önkoşulların (Git, Docker Desktop, Python 3.12+, Node.js 24+) kurulu olduğu Windows bilgisayarda depo kökünden şu betikler kullanılabilir:

| Betik                            | Ne zaman                      | Ne yapar                                                                                                                                                                                                                                                         |
| -------------------------------- | ----------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `scripts\windows\setup.bat`      | İlk kurulum (yeni klon)       | Gereksinimleri kontrol eder, `.env` yoksa oluşturur ve doldurmanız için durur, backend/frontend bağımlılıklarını kurar, Docker/MySQL'i başlatır, şemayı ve demo verisini yükler, sonra uygulamayı başlatır.                                                      |
| `scripts\windows\start.bat`      | Her gün                       | Önce temiz `main` dalını GitHub'dan güvenle günceller ve değişen bağımlılıkları kurar (başka dalda veya yerel değişiklik varsa atlar; `--no-pull` ile kapatılır). Sonra Docker/MySQL'i hazırlar, migration uygular, backend ve frontend'i açar, tarayıcıyı açar. |
| `scripts\windows\update.bat`     | En son `main` koduna geçmek   | Yerel değişiklikleri sorup güvenle saklar (`git stash`), `main` dalına geçip günceller, değişen bağımlılıkları kurar ve isterseniz demo verisini sıfırlar (`--yes-stash`, `--reset-demo` ile sormaz).                                                            |
| `scripts\windows\reset-demo.bat` | Demo verisini temizlemek için | **Tüm yerel veriyi siler** (Docker volume'ları). Onaydan sonra veritabanını sıfırlar ve demo verisini yeniden yükler.                                                                                                                                            |

> Not: `.env` dosyasındaki gerçek değerleri (parola, gizli anahtar vb.) betiklere yazmayın ve paylaşmayın.

Yedekleme için `backup-db.bat` ve `restore-db.bat` vardır: [Yedekleme ve geri yükleme](#yedekleme-ve-geri-yükleme).

**Linux / macOS karşılıkları** (sanal ortam etkin, aksi yazılmadıkça depo kökünde):

| Windows betiği                    | Komutlar                                                                                                                                                |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `setup.bat`                       | Aşağıdaki 1–5. adımlar                                                                                                                                  |
| `start.bat`                       | `docker compose up -d`; `backend/` içinde `alembic upgrade head` ve `uvicorn app.main:app --reload --port 8000`; `frontend/` içinde `npm run dev`       |
| `update.bat`                      | `git switch main && git pull --ff-only`; `backend/` içinde `pip install -r requirements-dev.txt` ve `alembic upgrade head`; `frontend/` içinde `npm ci` |
| `reset-demo.bat`                  | [6. Demo verisini temiz sıfırlama](#6-demo-verisini-temiz-sıfırlama)                                                                                    |
| `backup-db.bat`, `restore-db.bat` | `bash scripts/backup-db.sh`, `bash scripts/restore-db.sh <dosya>`                                                                                       |

Aşağıdaki elle kurulum adımları her ortamda geçerlidir; betikler aynı adımları otomatikleştirir.

### Gereksinimler

| Araç                           | Sürüm                   | Not                               |
| ------------------------------ | ----------------------- | --------------------------------- |
| Python                         | 3.12 veya üzeri         | CI 3.12 ve 3.14 ile test eder     |
| Node.js                        | 24 veya üzeri (npm ile) | CI Node 24 kullanır               |
| Docker Desktop / Docker Engine | Docker Compose v2 ile   | MySQL 8.4 ve Mailpit'i çalıştırır |
| Git                            | 2.23 veya üzeri         |                                   |

Docker kullanmadan yerel bir MySQL 8.4 de kullanılabilir. Bu durumda `stets` ve `stets_test` veritabanlarını `utf8mb4_turkish_ci` ile oluşturun ve `.env` dosyasındaki kullanıcıya yetki verin.

### 1. Depoyu klonlama

```bash
git clone https://github.com/SoDiablo/Stets.git
cd Stets
```

### 2. `.env` dosyası

Şablonu kopyalayın:

| Ortam              | Komut                         |
| ------------------ | ----------------------------- |
| Windows PowerShell | `Copy-Item .env.example .env` |
| Windows cmd        | `copy .env.example .env`      |
| Linux / macOS      | `cp .env.example .env`        |

Sonra `.env` içindeki örnek değerleri kendi değerlerinizle değiştirin. Bunu **ilk `docker compose up` komutundan önce** yapın: MySQL parolayı veri klasörünü ilk oluşturduğunda kaydeder.

> **`.env` dosyasını asla commit etmeyin.** Dosya `.gitignore` ile dışarıda tutulur. Aşağıdaki örnek değerler yalnızca yer tutucudur.

| Değişken                   | Açıklama                                                               | Örnek değer                 |
| -------------------------- | ---------------------------------------------------------------------- | --------------------------- |
| `APP_ENV`                  | Çalışma ortamı. `production` iken demo ve seed komutları çalışmaz.     | `development`               |
| `APP_TIMEZONE`             | Tarih hesaplarında ve günlük işlerde kullanılan saat dilimi            | `Europe/Istanbul`           |
| `APP_CORS_ORIGINS`         | API'ye istek atabilecek arayüz adresleri                               | `http://localhost:5173`     |
| `APP_DEMO_PASSWORD`        | Demo kullanıcılarının parolası (en az 8 karakter)                      | `<demo-parolaniz>`          |
| `DB_HOST`                  | MySQL sunucusu                                                         | `localhost`                 |
| `DB_PORT`                  | MySQL portu (Docker da bu portu kullanır)                              | `3306`                      |
| `DB_NAME`                  | Uygulama veritabanı                                                    | `stets`                     |
| `DB_USER`                  | Uygulamanın MySQL kullanıcısı                                          | `stets_app`                 |
| `DB_PASSWORD`              | Bu kullanıcının parolası                                               | `<veritabani-parolaniz>`    |
| `DB_TEST_NAME`             | Testlerin kullandığı ayrı veritabanı; `_test` ile bitmelidir           | `stets_test`                |
| `JWT_SECRET`               | Oturum belirtecini imzalayan gizli anahtar; uzun ve rastgele olmalıdır | `<uzun-rastgele-bir-metin>` |
| `JWT_EXPIRE_MINUTES`       | Hareketsizlikte oturumun sona erme süresi (dakika)                     | `30`                        |
| `AUTH_MAX_FAILED_ATTEMPTS` | Hesabı kilitleyen ardışık hatalı giriş sayısı                          | `3`                         |
| `AUTH_LOCK_MINUTES`        | Kilit süresi (dakika)                                                  | `15`                        |
| `SMTP_HOST`                | E-posta sunucusu (geliştirmede Mailpit)                                | `localhost`                 |
| `SMTP_PORT`                | E-posta sunucusu portu                                                 | `1025`                      |
| `SMTP_USER`                | E-posta kullanıcı adı (Mailpit için boş)                               |                             |
| `SMTP_PASSWORD`            | E-posta parolası (Mailpit için boş)                                    |                             |
| `SMTP_FROM`                | Gönderen adresi                                                        | `no-reply@stets.local`      |
| `FRONTEND_BASE_URL`        | Arayüzün adresi (e-posta bağlantıları için ayrılmıştır)                | `http://localhost:5173`     |
| `VITE_API_BASE_URL`        | Arayüzün API adresi; asla gizli bilgi içermemelidir                    | `/api/v1`                   |

### 3. MySQL ve Mailpit'i başlatma

```bash
docker compose up -d
docker compose ps
```

`docker compose ps` çıktısında `mysql` servisi **healthy** olana kadar bekleyin (genellikle birkaç saniye).

- MySQL: `127.0.0.1:3306` (`stets` ve `stets_test` veritabanları).
- Mailpit: SMTP `127.0.0.1:1025`, web arayüzü http://localhost:8025.

### 4. Sunucu (backend)

İlk terminalde:

```bash
cd backend
python -m venv .venv
```

Windows'ta `python` komutu yoksa: `py -3.12 -m venv .venv`.

Sanal ortamı etkinleştirin. Bu adımı her yeni terminalde, sunucu komutlarından önce tekrarlayın:

| Ortam              | Komut                          |
| ------------------ | ------------------------------ |
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| Windows cmd        | `.venv\Scripts\activate.bat`   |
| Linux / macOS      | `source .venv/bin/activate`    |

PowerShell betik çalıştırmayı reddederse ("running scripts is disabled"), kendi kullanıcınız için bir kez izin verin: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

Bağımlılıkları kurun, şemayı oluşturun, verileri yükleyin ve sunucuyu başlatın:

```bash
pip install -r requirements-dev.txt
alembic upgrade head
python -m app.seed
python -m app.demo
uvicorn app.main:app --reload --port 8000
```

| Komut                                       | Ne yapar                                                                                                                                                        |
| ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `alembic upgrade head`                      | Veritabanı şemasını oluşturur veya günceller                                                                                                                    |
| `python -m app.seed`                        | Rolleri, üç personel hesabını ve kategorileri ekler; tekrar çalıştırılabilir                                                                                    |
| `python -m app.demo`                        | Sunum için demo verisini yükler (yalnızca ürün olmayan bir veritabanında); `--check` adımları listeler, `--base-date 2027-01-08` tarihleri o güne göre hesaplar |
| `uvicorn app.main:app --reload --port 8000` | API'yi 8000 portunda başlatır; terminal açık kalır                                                                                                              |

`alembic` veya `uvicorn` komutu bulunamazsa aynı komutları Python üzerinden çalıştırın:

```bash
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```

Denetim: http://localhost:8000/api/v1/health yanıtında `"status":"ok"` görünmelidir. Swagger arayüzü: http://localhost:8000/api/docs.

### 5. Arayüz (frontend)

İkinci terminalde, depo kökünden:

```bash
cd frontend
npm ci
npm run dev
```

Tarayıcıda http://localhost:5173 adresini açın ve bir [demo hesabıyla](#demo) giriş yapın. Arayüzün çalışması için 4. adımdaki sunucunun açık olması gerekir.

### 6. Demo verisini temiz sıfırlama

Aşağıdaki komutlar **yerel veritabanındaki tüm veriyi siler** (test veritabanı dahil) ve demo verisini baştan yükler. Sunucuyu (uvicorn) önce durdurun.

Depo kökünde:

```bash
docker compose down -v
docker compose up -d
docker compose ps
```

`mysql` **healthy** olduktan sonra `backend` klasöründe, sanal ortam etkin iken:

```bash
python -m alembic upgrade head
python -m app.seed
python -m app.demo
python -m uvicorn app.main:app --reload --port 8000
```

### Yedekleme ve geri yükleme

Docker Compose ile çalışan MySQL içindir; `mysql` servisi açık olmalıdır. Kullanıcı ve parola `.env` dosyasından gelir, ekrana yazılmaz.

|            | Windows                                                             | Linux, macOS, Git Bash                                          |
| ---------- | ------------------------------------------------------------------- | --------------------------------------------------------------- |
| Yedek al   | `scripts\windows\backup-db.bat`                                     | `bash scripts/backup-db.sh`                                     |
| Geri yükle | `scripts\windows\restore-db.bat backups\stets-20270108-0900.sql.gz` | `bash scripts/restore-db.sh backups/stets-20270108-0900.sql.gz` |

- Yedek `backups/stets-YYYYAAGG-SSDD.sql.gz` adıyla yazılır; son 14 yedek kalır, eskiler silinir. `backups/` klasörü Git'e girmez ve kişisel veri içerir; güvenli bir yerde saklayın.
- Geri yükleme veritabanındaki **tüm veriyi değiştirir**. Önce sunucuyu durdurun. Betik `RESTORE` yazmanızı ister ve mevcut veriyi `backups/before-restore-*.sql.gz` olarak saklar.
- Geri yüklemeden sonra `backend` klasöründe `python -m alembic upgrade head` çalıştırın.
- Otomatik yedek için `backup-db.bat` dosyasını Windows Görev Zamanlayıcı'ya ekleyebilirsiniz.
- Onaylanmış bir KVKK talebinden **önceki** yedek geri yüklenirse silinen kişisel veriler geri gelir; talebi yeniden uygulayın.

---

<a id="demo"></a>

## Demo hesapları ve demo verisi

Hesaplar kurgusaldır ve yalnızca geliştirme ve sunum içindir. Bütün hesapların parolası, `.env` dosyanızdaki **`APP_DEMO_PASSWORD`** değeridir.

| Rol             | E-posta                | Ad Soyad                                                                              |
| --------------- | ---------------------- | ------------------------------------------------------------------------------------- |
| Yönetici        | `yonetici@stets.local` | Ayşe Yılmaz                                                                           |
| Depo Sorumlusu  | `depo@stets.local`     | Ahmet Demir                                                                           |
| Teknik Personel | `teknik@stets.local`   | Zeynep Arslan                                                                         |
| Üye             | `uye@stets.local`      | Burak Tan: sınırsız abonelik, yenilemesi açık, ertelenmiş randevu, telafi hakkı       |
| Üye             | `uye2@stets.local`     | Selin Ateş: 8 saatlik paket, kısmi ödeme, bekleyen ekipman talebi, gelinmeyen randevu |
| Üye             | `uye3@stets.local`     | Onur Yıldız: geciken ödeme, gecikmiş zimmet (BR-09)                                   |
| Üye             | `uye4@stets.local`     | Derya Koç: indirimli abonelik, ödendi; aydınlatma metnini ilk girişte görür           |
| Üye             | `uye5@stets.local`     | Emre Şahin: özel fiyat, ödeme bekliyor; aydınlatma metnini ilk girişte görür          |
| Üye             | `uye6@stets.local`     | Kerem Doğan: Sabit Saat (voleybol), dönemi yenilendi, yeni dönem ödeme bekliyor       |

`python -m app.demo` tüm kayıtları uygulamanın kendi service fonksiyonlarıyla oluşturur; stok rakamları, hareketler, uyarılar ve denetim kayıtları bir kullanıcının yapacağı işlemlerle aynıdır. İkinci kez çalıştırıldığında yeni kayıt eklemez.

| Kayıt     | Adet            | Ayrıntı                                                                                               |
| --------- | --------------- | ----------------------------------------------------------------------------------------------------- |
| Kullanıcı | 9               | 3 personel, 6 üye                                                                                     |
| Kategori  | 6               | Krampon, Top, Forma, Antrenman Malzemesi, Aksesuar, Tekstil                                           |
| Ürün      | 9               | Biri minimum stokta (Voleybol Topu), biri seri numaralı (Kaleci Eldiveni), biri stoksuz (Maç Forması) |
| Kişi      | 11              | 3 sporcu, 2 personel, 6 üye                                                                           |
| Saha      | 10              | Halı saha (2), basketbol, tenis, voleybol, havuz, fitness ve bunlara bağlı 3 soyunma odası            |
| QR kapısı | 6               | Tenis kortu, havuz ve fitness için giriş ve çıkış kodu                                                |
| Bakım     | 5               | 3 plan (biri 2 gün içinde, biri gecikmiş), 2 kayıt                                                    |
| Arıza     | 3               | Açık, Onarımda, Çözüldü                                                                               |
| Zimmet    | 10              | 5 açık (2'si gecikmiş), 5 kapalı; 4'ü randevu ekipmanı                                                |
| Abonelik  | 7               | Sınırsız, Paket ve Sabit Saat; ödendi, kısmi, geciken, bekleyen; 1 yenilenmiş dönem; kampanya planı   |
| Randevu   | 12 + Sabit Saat | Aktif, tamamlanan, gelinmeyen ve 1 kapanış nedeniyle ertelenen 2 randevu                              |

Temiz bir sıfırlamadan sonra Yönetici dashboard'u şu değerleri gösterir (02.01.2027'de doğrulandı):

| Gösterge                   | Değer          |
| -------------------------- | -------------- |
| Toplam Ürün                | 9              |
| Düşük Stok                 | 2              |
| Aktif Zimmet               | 5              |
| Gecikmiş İade              | 2              |
| Açık Arıza                 | 2              |
| Yaklaşan Bakım             | 2 (1 gecikmiş) |
| Bugünkü Randevular         | 3              |
| Ödeme Bekleyen Abonelikler | 4              |
| Bugün Alınan               | 500,00 TL      |
| Geciken Ödeme              | 1              |
| Ertelenen Randevular       | 2              |
| Bekleyen Ekipman Talepleri | 1              |

Demo tarihleri yükleme gününe göre hesaplanır; demo verisi yüklendikten sonraki günlerde gecikme ve bakım sayıları değişebilir.

![Giriş ekranı](docs/images/screenshots/01-giris.png)

---

<a id="kullanim"></a>

## Kullanım kılavuzu

Adımlar, başlıkta yazan rolle giriş yapıldığını varsayar.

### Randevu alma (Üye)

1. **Randevularım** ekranında **Randevu Al** düğmesine basın; branşı ve alanı seçin.
2. Tabloda **Boş** bir saate tıklayın, isterseniz ekipman ekleyin ve onaylayın.
3. Randevu **Yaklaşan randevular** altında görünür; oradan **İptal Et** ile iptal edilir.

### Üye adına randevu (Yönetici, Teknik Personel)

1. **Randevular** ekranında **Üye İçin Randevu** düğmesine basın; branşı, alanı ve boş saati seçin.
2. Açılan pencerede üyeyi ad veya telefonla arayın, kartındaki abonelik ve saat bilgisini kontrol edin.
3. Gerekirse ekipman ekleyip onaylayın. Üyeye bildirim gider.

### Abonelik tanımlama ve ödeme alma (Yönetici, Teknik Personel)

1. **Abonelikler** ekranında **Yeni Abonelik** düğmesine basın, üyeyi ve plan kartını seçin.
2. Başlangıç tarihini girin (Sabit Saat için alan, gün ve saat de); gerekirse indirim veya özel fiyat yazıp kaydedin.
3. Aboneliğin satırındaki **Ödeme Kaydet** düğmesine basın; tutarı ve yöntemi girin. Kısmi ödemede kalan tutar görünür.
4. Yanlış girilen ödemeyi Yönetici **Düzelt** ile gerekçe yazarak düzeltir.

### Yenileme (Üye, Yönetici, Teknik Personel)

1. Üye **Aboneliğim** ekranında **Aboneliği Yenile**, personel Abonelik Ayrıntısı'nda **Yenile** düğmesine basar. Düğme bitişe 5 gün kala görünür.
2. Yeni dönemi ve tutarı kontrol edip onaylayın.
3. Ödeme alınınca personel yeni döneme ödemeyi kaydeder; durum "Ödendi" olur.

### Kapanış ekleme (Yönetici, Teknik Personel)

1. **Saha Yönetimi** ekranında sahayı açın ve **Kapanışlar** sekmesinde **Kapanış ekle** düğmesine basın.
2. Başlangıç ve bitişi, kapanış gerekçesini yazıp kaydedin.
3. Aralıktaki randevular ertelenir, üyelere bildirim ve telafi hakkı gider.

### QR ile giriş (Üye; kapıda Yönetici, Teknik Personel)

1. Üye **QR Okut** ile kapıda asılı kodu okutur ya da **QR Oluştur** ekranındaki kodu kapı kamerasına gösterir.
2. Kapı kamerası için personel **QR Kapıları** ekranında **Kapı Okuyucu** düğmesine, ardından **Okuyucuyu Başlat** düğmesine basar.
3. Ekranda onay veya ret nedeni görünür. Çıkışta aynı adımlar çıkış kapısında tekrarlanır.

### KVKK talebi (Üye, Yönetici)

1. Üye **Verilerim** ekranından verilerini indirir veya silme talebi gönderir.
2. Yönetici **KVKK Talepleri** ekranında talebi onaylar (üye anonimleştirilir, geri alınamaz) ya da gerekçeyle reddeder. Açık zimmet önce iade alınmalıdır.

### Stok girişi (Depo Sorumlusu)

1. **Stok Yönetimi** menüsünü açın; **Ürünler** sekmesinde ürünü bulun (arama ve kategori filtresi kullanılabilir).
2. Ürünün satırına tıklayarak detay sayfasını açın.
3. **Stok Girişi** düğmesine basın, miktarı ve açıklamayı yazıp kaydedin.
4. Yeni miktar detay sayfasında, hareket **Stok Hareketleri** sekmesinde görünür. Stok minimumun üstüne çıktıysa düşük stok uyarısı kapanır.

### Zimmet verme (Depo Sorumlusu)

1. **Zimmet / İade** menüsünü açın.
2. **Zimmet Ver** kartında kişiyi, ekipmanı, miktarı ve teslim (planlanan iade) tarihini seçin.
3. **Zimmet Ver** düğmesine basın. Stok aynı anda düşer.
4. Kişinin gecikmiş zimmeti varsa işlem reddedilir; bu durumda Yönetici aynı ekranda gerekçe yazarak tek seferlik istisna tanıyabilir.

### İade alma (Depo Sorumlusu)

1. **Zimmet / İade** ekranında **Aktif Zimmetler** sekmesini açın ("Yalnız gecikmiş zimmetler" ile gecikmişler süzülebilir).
2. İade edilecek zimmeti seçin.
3. **İade miktarı** ve **İade durumu** (Sağlam, Hasarlı, Kayıp) girin; hasarlı iadede **Hasar açıklaması** yazın.
4. **İadeyi Kaydet** düğmesine basın. Sağlam miktar stoğa döner, hasarlı miktar için arıza kaydı açılır.

### Arızadan onarıma (Teknik Personel)

1. **Arıza Takibi** ekranında arıza bildirin veya hasarlı iadeyle açılan arızayı listede bulun.
2. Arızanın detayını açın.
3. Sırasıyla **İncelemeye Al**, **Onarıma Al** ve **Çözüldü Olarak Kapat** adımlarını uygulayın.
4. Arıza kapanınca ekipman kullanılabilir stoğa döner ve **Kullanılamaz Ekipmanlar** listesinden çıkar.

### Hurda talebi ve onayı (Teknik Personel, Depo Sorumlusu)

1. Teknik Personel arıza detayında **Hurda Talebi Gönder** düğmesine basar, hurda miktarını ve gerekçesini yazar.
2. Depo Sorumlusu **Arıza Takibi** ekranındaki **Hurda Talepleri** kartında talebi görür. Yönetici aynı kartı yalnızca görüntüler.
3. Depo Sorumlusu **Onayla** veya **Reddet** düğmesine basar (ret için gerekçe zorunludur). Onaylanan miktar stoktan düşülür; hurdaya ayrılan arıza yeniden açılamaz.

### Bakım planından bakım kaydına (Teknik Personel)

1. **Bakım & Onarım** ekranında **Bakım Planı Ekle** ile saha, bakım türü ve periyodu girin. Sistem sonraki bakım tarihini hesaplar.
2. Bakım yapıldığında **Bakım Planları** sekmesinde planın satırındaki **Kaydet** düğmesine ya da **Bakım Kaydı Ekle** düğmesine basın.
3. Tarihi, işlemi, kullanılan malzemeyi, süreyi ve notları girip kaydedin. Planın sonraki tarihi ilerler ve bakım uyarısı kapanır.
4. Kayıtlar **Bakım Kayıtları** sekmesinde ve saha detayındaki **Bakım Geçmişi** sekmesinde görünür.

### Rapor alma ve dışa aktarma (Yönetici, Depo Sorumlusu, Teknik Personel)

1. **Raporlar** ekranını açın ve rapor türünü seçin.
2. Filtreleri seçin (tarih aralığı, kategori, kişi, saha vb.).
3. **PDF indir** veya **Excel indir** ile filtrelere uyan tüm satırları indirin; **Yazdır** ile raporu yazdırın.

### Parola değiştirme (tüm roller)

1. **Ayarlar** ekranını açın.
2. Mevcut parolanızı ve yeni parolanızı (iki kez) girin.
3. **Parolayı Değiştir** düğmesine basın. Mevcut parolanın yanlış girilmesi hesabı kilitlemeye sayılmaz.

---

<a id="api"></a>

## API

- Swagger arayüzü: http://localhost:8000/api/docs (OpenAPI JSON: http://localhost:8000/api/openapi.json)
- Temel yol: `/api/v1`
- Kimlik doğrulama: `POST /api/v1/auth/login` başarılı olunca `stets_session` httpOnly çerezi gelir; sonraki istekler bu çerezle yapılır. Swagger'dan denemek için önce aynı tarayıcıda giriş yapın.
- Tek silme uç noktası `DELETE /records/{tür}/{no}`: yalnızca Yönetici, yalnızca hiç kullanılmamış kayıt ([Güvenli silme](#güvenli-silme)). Diğer kayıtlar pasife alınır.
- Toplam 120 yol (path) ve 140 uç nokta vardır.

| Grup              | Yol                                                                                                                          | Başlıca işlemler                                                                 |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| Kimlik doğrulama  | `/auth`                                                                                                                      | `login`, `logout`, `me`, `password/change`                                       |
| Kullanıcılar      | `/roles`, `/users`                                                                                                           | Rol listesi, kullanıcı ekleme, düzenleme, durum (pasife alma)                    |
| Kategoriler       | `/categories`                                                                                                                | Liste, ekleme, ad değiştirme                                                     |
| Ürünler           | `/equipment`                                                                                                                 | Liste, ekleme, düzenleme, durum, ürünün hareketleri                              |
| Stok hareketleri  | `/stock-movements`                                                                                                           | Hareket listesi, giriş / çıkış / düzeltme                                        |
| Kişiler           | `/persons`                                                                                                                   | Liste, ekleme, düzenleme, durum, kişinin zimmetleri, yönetici istisnası          |
| Zimmetler         | `/assignments`                                                                                                               | Liste, detay, zimmet verme, iade (`/returns`)                                    |
| Sahalar           | `/facilities`                                                                                                                | Liste, detay, ekleme, düzenleme, durum değiştirme, durum geçmişi                 |
| Bakım planları    | `/maintenance-plans`                                                                                                         | Liste, ekleme, düzenleme                                                         |
| Bakım kayıtları   | `/maintenance-records`                                                                                                       | Liste, ekleme                                                                    |
| Arızalar          | `/faults`                                                                                                                    | Liste, bildirme, durum geçişi, kullanılamaz ekipmanlar, hurda talebi, onay / ret |
| Dashboard         | `/dashboard/summary`                                                                                                         | Göstergeler ve açık uyarılar                                                     |
| Üyeler            | `/members`                                                                                                                   | Kayıt olma, liste, ekleme, düzenleme                                             |
| Randevular        | `/reservations`, `/me/reservations`                                                                                          | Alanlar ve boş saatler, randevu, iptal, kapanış, ekipman talepleri, Sabit Saat   |
| Abonelikler       | `/subscriptions`, `/me/subscriptions`                                                                                        | Liste, tanımlama, fiyat, not, yenileme, kapatma, ödeme ve düzeltme               |
| Planlar, ödemeler | `/subscription-plans`, `/subscription-payments`, `/subscription-history`                                                     | Plan kartları, ödeme listesi ve özeti, geçmiş                                    |
| QR ile giriş      | `/access`                                                                                                                    | Kapı kodları, QR okutma, kapı okuyucu, erişim QR'ı, içeridekiler                 |
| Bildirimler       | `/notifications`                                                                                                             | Liste, okundu yapma                                                              |
| Raporlar          | `/reports/{stock-status,stock-movements,equipment-usage,maintenance,reservations,subscriptions,payments,collections}/export` | PDF veya Excel dosyası                                                           |
| Denetim           | `/audit-logs`                                                                                                                | Denetim kayıtları (yalnızca Yönetici)                                            |
| Sağlık            | `/health`                                                                                                                    | Sürüm, veritabanı ve zamanlayıcı durumu (oturum gerekmez; `/api/health` de olur) |
| KVKK              | `/privacy`, `/me/data`, `/me/erasure-requests`                                                                               | Metin sürümü, verilerim, silme talebi, onay / ret                                |
| Güvenli silme     | `/records`                                                                                                                   | Silinebilecek kayıtlar, kullanılmamış kaydı silme (yalnızca Yönetici)            |

---

<a id="testler"></a>

## Testler

### Çalıştırma

Sunucu testleri gerçek bir MySQL test veritabanında (`DB_TEST_NAME`, varsayılan `stets_test`) çalışır; bu yüzden MySQL açık olmalıdır (`docker compose up -d`). Test çalıştırması bu veritabanını silip yeniden oluşturur, `DB_NAME` veritabanına dokunmaz. Aynı test veritabanını kullandıkları için **aynı anda yalnızca bir pytest süreci** çalıştırın.

|                | Sunucu (`backend/`, sanal ortam etkin) | Arayüz (`frontend/`)   |
| -------------- | -------------------------------------- | ---------------------- |
| Testler        | `pytest`                               | `npm test`             |
| Lint           | `ruff check .`                         | `npm run lint`         |
| Biçim denetimi | `ruff format --check .`                | `npm run format:check` |
| Biçimlendirme  | `ruff format .`                        | `npm run format`       |
| Tür denetimi   | -                                      | `npm run typecheck`    |
| Derleme        | -                                      | `npm run build`        |

### Sonuçlar (02.01.2027)

| Kısım           | Sonuç                             |
| --------------- | --------------------------------- |
| Sunucu (pytest) | 2298 test, 2298 başarılı          |
| Arayüz (Vitest) | 54 dosyada 693 test, 693 başarılı |

Her test çalıştırmasıyla iki yapı denetimi de çalışır: `backend/tests/core/test_import_graph.py` (modül sınırları) ve `backend/tests/core/test_no_delete.py` (izin verilen tek silme yolu dışında silme uç noktası veya silme kodu olmaması).

### Uçtan uca akış testleri

`backend/tests/integration/test_flows.py`, modülleri birlikte çalıştıran senaryoları API üzerinden test eder. Örnekler: zimmetin stoğu düşmesi, stoktan fazla zimmetin reddedilmesi, yönetici istisnasının tek kullanımlık olması, sağlam / hasarlı / kayıp iade, kısmi iade, gecikme ve kapanış, depoda arıza ve onarım, bakım kaydının uyarıyı kapatması ve saha durum kuralları.

### Elle test senaryoları (T1)

Ana akışları kapsayan TC-01–TC-08 senaryoları, modül sahibi olmayan bir ekip üyesi tarafından çalıştırıldı. 14.12.2026'daki son çalıştırmada **8/8 senaryo başarılı** oldu. Senaryo tablosu ve kanıtlar: [issue #31](https://github.com/SoDiablo/Stets/issues/31).

### Hata kayıtları ve tekrar test

Bulunan hatalar GitHub Issues'ta açıldı, ayrı dalda düzeltildi, hatayı yakalayan test eklendi ve PR birleştirilmeden önce CI'da tekrar çalıştırıldı.

| Issue | Hata                                                                   | Düzelten        | PR   | Tarih      |
| ----- | ---------------------------------------------------------------------- | --------------- | ---- | ---------- |
| #42   | Ekipman tablo modeli yüklenmediği için zimmet ve iade kaydedilemiyordu | Kusai Aksoy     | #53  | 12.12.2026 |
| #43   | Zimmet / İade ekranında hatalar kullanıcıya gösterilmiyordu            | Hussam Alsharif | #57  | 12.12.2026 |
| #44   | Yönetici yetkisi olmayan düğmeleri görüyordu                           | Hussam Alsharif | #58  | 12.12.2026 |
| #45   | Kişiler listesinde yalnızca ilk 20 kişi görünüyordu                    | Hussam Alsharif | #60  | 12.12.2026 |
| #46   | Kişi araması "Zimmet Ver"de seçilen kişiyi siliyordu                   | Hussam Alsharif | #59  | 12.12.2026 |
| #47   | Zimmet API'si sözleşmeye uymuyordu                                     | Hussam Alsharif | #56  | 12.12.2026 |
| #48   | İade gelecek bir tarihle veya zimmetten önceye tarihlenebiliyordu      | Hussam Alsharif | #61  | 12.12.2026 |
| #49   | API yalnızca boşluktan oluşan kişi adını kabul ediyordu                | Hussam Alsharif | #62  | 12.12.2026 |
| #67   | Kişi Ekle boş Ad Soyad girişinde hata göstermiyordu                    | Hussam Alsharif | #68  | 12.12.2026 |
| #50   | Bakımdaki saha bakım kaydı olmadan yeniden açılabiliyordu (BR-12)      | Hilana Nassar   | #77  | 14.12.2026 |
| #51   | Çok büyük saha kapasitesi sunucu hatası veriyordu                      | Hilana Nassar   | #80  | 14.12.2026 |
| #110  | Aynı arıza için birden fazla hurda talebi ve stoktan fazla miktar      | Kusai Aksoy     | #111 | 16.12.2026 |

---

<a id="ci"></a>

## CI (Sürekli entegrasyon)

GitHub Actions iş akışı (`.github/workflows/ci.yml`) her pull request'te, `main` dalına her push'ta ve elle tetiklendiğinde çalışır. Üç iş vardır:

| İş                    | Ortam                     | Çalıştırdıkları                                                                                    |
| --------------------- | ------------------------- | -------------------------------------------------------------------------------------------------- |
| Backend (Python 3.12) | Ubuntu, MySQL 8.4 servisi | `pip install -r requirements-dev.txt`, `ruff check .`, `ruff format --check .`, `pytest`           |
| Backend (Python 3.14) | Ubuntu, MySQL 8.4 servisi | Yukarıdakinin aynısı                                                                               |
| Frontend              | Ubuntu, Node 24           | `npm ci`, `npm run format:check`, `npm run lint`, `npm run typecheck`, `npm test`, `npm run build` |

CI'daki veritabanı parolası ve JWT anahtarı yalnızca CI için yer tutuculardır; gerçek gizli bilgi değildir.

![CI başarılı](docs/images/screenshots/32-ci-green.png)

![Şekil 12 - CI hattı](docs/images/diagrams/d12-ci-pipeline.png)

_Şekil 12 - CI hattı_

---

<a id="gelistirme"></a>

## Geliştirme süreci

1. **Issue.** Her iş bir GitHub issue'su olarak açılır ve GitHub Projects panosuna eklenir.
2. **Dal (branch).** İş için `main` dalından bir dal açılır. Adlandırma: `<tür>/<github-adı>-<konu>`. Örnekler:
   - `feature/linassar-inventory`, `feature/hussam-alsharif-assignments`, `feature/hilananassar-facilities` (modül dalları)
   - `feat/hussam-cr1-manager-exception`, `feat/sodiablo-settings`
   - `fix/hilananassar-facility-capacity-51`, `fix/sodiablo-audit-ui`
   - `docs/sodiablo-readme`
3. **Pull request.** PR açıklamasında `Closes #n` ile issue bağlanır ve hangi testlerin çalıştırıldığı yazılır.
4. **İnceleme.** PR'ı başka bir ekip üyesi inceler.
5. **CI.** Üç CI işinin de başarılı olması gerekir.
6. **Birleştirme.** PR merge commit ile `main` dalına birleştirilir; böylece her üyenin commit'leri kendi adıyla kalır.

Kurallar:

- `main` dalına doğrudan push yapılmaz; force push yapılmaz.
- `.env` dosyaları, parolalar ve yerel planlama klasörleri commit edilmez.

**Commit mesajları** [Conventional Commits](https://www.conventionalcommits.org/) biçimindedir. Depodan gerçek örnekler:

```text
feat(assignments): add one-use manager exception for BR-09 (#84)
feat(faults): add scrap request and manager approval (#87)
fix(assignments): show required-field errors in person form (#67)
test(faults): cover scrap approval flow (#91)
style(assignments): space the persons filter row from the table (#93)
feat(reports): add PDF and Excel export to the report screen for UI-4 (#96)
```

**İnceleme eşleşmeleri** (PR kayıtlarından):

| PR sahibi       | İnceleyen                                   |
| --------------- | ------------------------------------------- |
| Lina Nassar     | Hussam Alsharif, Kusai Aksoy                |
| Hussam Alsharif | Lina Nassar, Kusai Aksoy                    |
| Hilana Nassar   | Lina Nassar, Kusai Aksoy                    |
| Kusai Aksoy     | Hussam Alsharif, Lina Nassar, Hilana Nassar |

![Şekil 13 - Git akışı](docs/images/diagrams/d13-git-akisi.png)

_Şekil 13 - Git akışı_

---

<a id="proje-yonetimi"></a>

## Proje yönetimi

| Araç                              | Kullanım                                                                     | Bağlantı                                           |
| --------------------------------- | ---------------------------------------------------------------------------- | -------------------------------------------------- |
| GitHub Projects ("STETS - Board") | Kod işleri: issue'lar, PR'lar ve durumları (Todo, In Progress, Review, Done) | https://github.com/users/SoDiablo/projects/1       |
| Trello                            | Toplantılar, test senaryoları ve rapor işleri                                | https://trello.com/b/K6Uq5bXa/stets-proje-yonetimi |

![GitHub Projects panosu](docs/images/screenshots/30-github-projects.png)

![Trello panosu](docs/images/screenshots/31-trello.png)

---

<a id="toplantilar"></a>

## Müşteri toplantıları ve değişiklik talepleri

### Toplantılar

| No  | Toplantı                                                               | Tarih ve saat     | Yöntem      | Sonuç                                                                        |
| --- | ---------------------------------------------------------------------- | ----------------- | ----------- | ---------------------------------------------------------------------------- |
| 1   | Başlangıç (kickoff): kapsam, S1–S4 süreçleri, MVP                      | 14.12.2026, 13:45 | Google Meet | CR-1–CR-4 MVP'ye alındı (PR #88–#91)                                         |
| 2   | Ara demo                                                               | 14.12.2026, 20:15 | Google Meet | Arayüz notları: UI-1 Zimmet, UI-2 Denetim Kayıtları, UI-3 Arıza (PR #97–#99) |
| 3   | Son kabul: kabul formu (39 madde) birlikte dolduruldu, MATRİS onayladı | 15.12.2026, 20:05 | Google Meet | MATRİS onayladı; son arayüz notları UI-6 (Issue #110, PR #111)               |

### Değişiklik talepleri (CR)

İlk toplantıda MATRİS, Kapsam Onay Dokümanında ertelenen dört maddenin ertelenmesini kabul etmedi. Dört madde değişiklik talebi olarak MVP'ye alındı.

| CR   | Gereksinim    | Konu                                    | Issue                                              | PR                                               | Durum                   |
| ---- | ------------- | --------------------------------------- | -------------------------------------------------- | ------------------------------------------------ | ----------------------- |
| CR-1 | BR-09         | Gecikmiş zimmet için yönetici istisnası | [#84](https://github.com/SoDiablo/Stets/issues/84) | [#88](https://github.com/SoDiablo/Stets/pull/88) | Tamamlandı (14.12.2026) |
| CR-2 | FR-37         | Kullanılamaz ekipman listesi            | [#85](https://github.com/SoDiablo/Stets/issues/85) | [#89](https://github.com/SoDiablo/Stets/pull/89) | Tamamlandı (14.12.2026) |
| CR-3 | FR-42         | Denetim kayıtları ekranı                | [#86](https://github.com/SoDiablo/Stets/issues/86) | [#90](https://github.com/SoDiablo/Stets/pull/90) | Tamamlandı (14.12.2026) |
| CR-4 | FR-36 + BR-14 | Hurda talebi ve yönetici onayı          | [#87](https://github.com/SoDiablo/Stets/issues/87) | [#91](https://github.com/SoDiablo/Stets/pull/91) | Tamamlandı (14.12.2026) |

### Arayüz düzeltmeleri

| Kod  | Kaynak      | Ekran                                                                                                     | PR   |
| ---- | ----------- | --------------------------------------------------------------------------------------------------------- | ---- |
| UI-1 | Toplantı 2  | Zimmet / İade                                                                                             | #97  |
| UI-2 | Toplantı 2  | Denetim Kayıtları                                                                                         | #98  |
| UI-3 | Toplantı 2  | Arıza Takibi                                                                                              | #99  |
| UI-4 | Ekip kararı | Raporlar (FR-39–FR-41)                                                                                    | #100 |
| UI-5 | Ekip kararı | Ayarlar (FR-05 1. kısmı)                                                                                  | #102 |
| UI-6 | Toplantı 3  | Sayı alanları, hurda talepleri, Zimmet Ver, Aktif Zimmetler, Kişi Detayı, arıza durum sırası, bakım planı | #111 |

---

<a id="guvenlik"></a>

## Güvenlik notları

- **Parolalar** bcrypt ile özetlenerek saklanır (maliyet 12); düz metin parola veritabanında, günlüklerde veya yanıtlarda yer almaz.
- **Oturum** JWT ile, JavaScript'in okuyamadığı httpOnly bir çerezde (`stets_session`, `Secure`, `SameSite=Strict`) tutulur.
- **Oturum süresi** 30 dakikalık hareketsizlikten sonra sona erer; her istek süreyi yeniler.
- **Hesap kilitleme:** 3 ardışık hatalı girişten sonra hesap 15 dakika kilitlenir.
- **Rol denetimi** her uç noktada sunucu tarafında yapılır; arayüzdeki gizleme yalnızca kolaylık içindir.
- **Parametrik sorgular:** tüm sorgular SQLAlchemy ORM ile yapılır; girdiler Pydantic ile doğrulanır.
- **Güvenli silme:** yalnızca hiç kullanılmamış tanım kayıtlarını, yalnızca Yönetici silebilir; kullanılmış kayıtlar pasife alınır. Ödeme, stok hareketi, zimmet, bakım ve denetim kayıtları silinemez.
- **Hata numarası:** beklenmeyen hatada kullanıcı Türkçe bir mesaj ve hata numarası görür; ayrıntı aynı numarayla yalnızca sunucu günlüğündedir.
- **Gizli bilgiler** depoda tutulmaz: `.env` dosyası `.gitignore` içindedir ve `.env.example` yalnızca yer tutucu değerler içerir.

---

<a id="sinirlamalar"></a>

## Bilinen sınırlamalar

- **E-posta ile parola sıfırlama (FR-05, 2. kısım) ertelendi.** Giriş ekranındaki parola sıfırlama sayfası, kullanıcıyı yöneticisine yönlendirir.
- **E-posta ve SMS bildirimi yoktur.** Bildirimler yalnızca sistem içindedir (zil, Bildirimlerim ve dashboard).
- **Üst çubuktaki genel arama kutusu henüz çalışmaz;** kullanıldığında "Genel arama henüz kullanılamıyor" mesajı gösterilir. Her listenin kendi araması çalışır.
- **Online ödeme yoktur;** tesiste alınan ödeme elle kaydedilir.
- **Kamera** (QR Okut, Kapı Okuyucu) yalnızca HTTPS veya `localhost` adresinde açılır.
- **KVKK metinleri örnektir;** gerçek kullanımdan önce tesis tarafından gözden geçirilmelidir.
- **Dashboard grafikleri** MVP dışında bırakıldı; dashboard göstergelerden ve uyarı listesinden oluşur.
- **Tek tesis kompleksi** desteklenir; birden çok kompleks yoktur.
- **Yerel kurulum:** sistem geliştirme ortamında yerel olarak çalışır; HTTPS yapılandırılmamıştır, yedek elle alınır ([Yedekleme ve geri yükleme](#yedekleme-ve-geri-yükleme)). Çevrimiçi demo, HTTPS sağlayan Railway üzerinde çalışır; orada da otomatik yedek yoktur.
- **Tek API süreci:** zamanlayıcı API süreci içinde çalıştığı için API birden çok worker ile çalıştırılmamalıdır.

---

<a id="sorun-giderme"></a>

## Sorun giderme

| Sorun                                                                                          | Neden                                                                     | Çözüm                                                                                                                               |
| ---------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| Girişte "Beklenmeyen bir hata oluştu" mesajı                                                   | Sunucu MySQL'e ulaşamıyor (Docker kapalı veya `mysql` servisi çalışmıyor) | `docker compose up -d` çalıştırın, `docker compose ps` ile `mysql` servisinin **healthy** olduğunu görün, sonra yeniden deneyin     |
| `'alembic' is not recognized` / `'uvicorn' is not recognized`                                  | Sanal ortam etkin değil veya betik klasörü PATH'te değil                  | Sanal ortamı etkinleştirin ya da `python -m alembic upgrade head` ve `python -m uvicorn app.main:app --reload --port 8000` kullanın |
| cmd'de `Activate.ps1` hiçbir şey yapmıyor                                                      | `Activate.ps1` PowerShell betiğidir                                       | cmd'de `.venv\Scripts\activate.bat` kullanın                                                                                        |
| PowerShell'de "running scripts is disabled"                                                    | Betik çalıştırma kapalı                                                   | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`                                                                               |
| `docker compose up` portun kullanımda olduğunu söylüyor (3306, 1025 veya 8025)                 | Başka bir MySQL veya Mailpit çalışıyor                                    | O servisi durdurun ya da `.env` içinde başka bir `DB_PORT` verin (sunucu aynı değeri okur)                                          |
| `uvicorn` veya `npm run dev` portun kullanımda olduğunu söylüyor (8000 / 5173)                 | Sunucu veya arayüz zaten başka bir terminalde açık                        | Eski terminali kapatın ya da o portu kullanan süreci durdurun                                                                       |
| `docker` komutları "Cannot connect to the Docker daemon" / "pipe ... not found" hatası veriyor | Docker Desktop çalışmıyor                                                 | Docker Desktop'ı başlatın, açılmasını bekleyin, komutu tekrarlayın                                                                  |
| `DB_PASSWORD` değiştirildikten sonra `Access denied for user 'stets_app'`                      | MySQL ilk açılıştaki parolayı saklar                                      | [Demo verisini temiz sıfırlama](#kurulum) adımlarını uygulayın (`docker compose down -v` tüm veriyi siler)                          |
| `python -m app.demo` reddediyor                                                                | Veritabanında demo dışı ürünler var veya `APP_ENV=production`             | Temiz sıfırlama yapın; `APP_ENV` değerini `development` yapın                                                                       |
| Arayüzde `/api` istekleri hata veriyor                                                         | Sunucu çalışmıyor                                                         | 4. adımdaki sunucuyu başlatın; http://localhost:8000/api/health adresini kontrol edin                                               |
| Sunucu testleri veritabanına bağlanamıyor                                                      | MySQL kapalı                                                              | `docker compose up -d`                                                                                                              |

---

<a id="ekran-goruntuleri"></a>

## Ekran görüntüleri

|                                                                                                        |                                                                                                   |
| ------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------- |
| ![Giriş ekranı](docs/images/screenshots/01-giris.png)                                                  | ![Dashboard - Yönetici](docs/images/screenshots/02-dashboard-yonetici.png)                        |
| ![Dashboard - Depo Sorumlusu](docs/images/screenshots/03-dashboard-depo.png)                           | ![Dashboard - Teknik Personel](docs/images/screenshots/04-dashboard-teknik.png)                   |
| ![Ürün listesi](docs/images/screenshots/05-urunler.png)                                                | ![Ürün detayı ve stok girişi](docs/images/screenshots/06-urun-detay-stok-girisi.png)              |
| ![Stok hareketleri](docs/images/screenshots/07-stok-hareketleri.png)                                   | ![Kategoriler](docs/images/screenshots/08-kategoriler.png)                                        |
| ![Zimmet / İade - kişiler](docs/images/screenshots/09-zimmet-kisiler.png)                              | ![Kişi ekleme penceresi](docs/images/screenshots/10-kisi-ekle-modal.png)                          |
| ![Zimmet verme](docs/images/screenshots/11-zimmet-ver.png)                                             | ![Aktif zimmetler ve gecikmiş zimmetler](docs/images/screenshots/12-aktif-zimmetler-gecikmis.png) |
| ![İade alma](docs/images/screenshots/13-iade-al.png)                                                   | ![Yönetici istisnası](docs/images/screenshots/14-yonetici-istisnasi.png)                          |
| ![Saha yönetimi](docs/images/screenshots/15-saha-yonetimi.png)                                         | ![Saha detayı](docs/images/screenshots/16-saha-detay.png)                                         |
| ![Saha durumunu değiştirme ve BR-12 kontrolü](docs/images/screenshots/17-saha-durum-degistir-br12.png) | ![Bakım planları](docs/images/screenshots/18-bakim-planlari.png)                                  |
| ![Bakım kaydı ekleme](docs/images/screenshots/19-bakim-kaydi-ekle.png)                                 | ![Arıza takibi](docs/images/screenshots/20-ariza-takibi.png)                                      |
| ![Arıza detayı](docs/images/screenshots/21-ariza-detay.png)                                            | ![Kullanılamaz ekipmanlar](docs/images/screenshots/22-kullanilamaz-ekipmanlar.png)                |
| ![Hurda talepleri](docs/images/screenshots/23-hurda-talepleri.png)                                     | ![Raporlar - stok durumu](docs/images/screenshots/24-raporlar-stok.png)                           |
| ![Raporlar - PDF ve Excel](docs/images/screenshots/25-raporlar-pdf-excel.png)                          | ![Denetim kayıtları](docs/images/screenshots/26-denetim-kayitlari.png)                            |
| ![Kullanıcı yönetimi](docs/images/screenshots/27-kullanici-yonetimi.png)                               | ![Ayarlar](docs/images/screenshots/28-ayarlar.png)                                                |
| ![Yetkisiz erişim ekranı](docs/images/screenshots/29-yetkisiz-erisim-403.png)                          | ![GitHub Projects panosu](docs/images/screenshots/30-github-projects.png)                         |
| ![Trello panosu](docs/images/screenshots/31-trello.png)                                                | ![CI başarılı](docs/images/screenshots/32-ci-green.png)                                           |
| ![Randevu Al](docs/images/screenshots/33-randevu-al.png)                                               | ![Ödemeler](docs/images/screenshots/34-odemeler.png)                                              |
| ![Aboneliğim](docs/images/screenshots/35-aboneligim.png)                                               | ![QR Kapıları](docs/images/screenshots/36-qr-kapilari.png)                                        |
| ![Üye kaydı ve KVKK onayı](docs/images/screenshots/37-uye-kayit-kvkk.png)                              | ![Ekipman Talepleri](docs/images/screenshots/38-ekipman-talepleri.png)                            |
| ![QR Okut](docs/images/screenshots/39-qr-okut.png)                                                     | ![QR Oluştur](docs/images/screenshots/40-qr-olustur.png)                                          |
| ![Kapı Okuyucu - üye fotoğrafı (üretilmiş avatar)](docs/images/screenshots/41-kapi-okuyucu.png)        | ![Giriş geçmişim](docs/images/screenshots/42-giris-gecmisim.png)                                  |
| ![Abonelik Planları](docs/images/screenshots/43-abonelik-planlari.png)                                 | ![Aboneliği Yenile](docs/images/screenshots/44-abonelik-yenile.png)                               |
| ![Kapanışlar](docs/images/screenshots/45-kapanislar.png)                                               | ![Soyunma odası arızası](docs/images/screenshots/46-soyunma-odasi-arizasi.png)                    |
| ![Tahsilat raporu](docs/images/screenshots/47-tahsilat-raporu.png)                                     | ![KVKK Talepleri](docs/images/screenshots/48-kvkk-talepleri.png)                                  |
| ![Verilerim](docs/images/screenshots/49-verilerim.png)                                                 | ![Güvenli silme onayı](docs/images/screenshots/50-guvenli-silme.png)                              |
| ![Türkçe takvim](docs/images/screenshots/51-turkce-tarih.png)                                          | ![Uygulamayı yükle](docs/images/screenshots/52-uygulama-yukle-telefon.png)                        |
| ![Bildirimler](docs/images/screenshots/53-bildirimler.png)                                             | ![Randevuda ekipman isteme](docs/images/screenshots/54-randevu-ekipman.png)                       |
| ![Bildirimlerim - giriş bildirimi](docs/images/screenshots/55-bildirimlerim.png)                       |                                                                                                   |

---

<a id="yapay-zeka"></a>

## Yapay zekâ kullanım beyanı

Bu projede yapay zekâ araçları, ekip üyelerinin denetimi ve sorumluluğu altında yardımcı araç olarak kullanılmıştır.

### Kullanılan araçlar

| Araç                                                           | Kullanan        | Kullanım amacı                                                                                                                                                                          |
| -------------------------------------------------------------- | --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Claude (Anthropic)                                             | Kusai Aksoy     | Planlama, görev dağılımı, kodlama ajanlarına verilecek görev tanımlarının yazılması, pull request incelemeleri, toplantı hazırlıkları ve tutanak taslakları, README ve rapor taslakları |
| OpenCode kodlama ajanı (Claude, MiniMax M3, ChatGPT modelleri) | Kusai Aksoy     | Çekirdek modül, entegrasyon, demo verisi, raporlar, ayarlar ve arayüz düzeltmelerinin kodlanması ve testlerinin yazılması                                                               |
| ChatGPT                                                        | Kusai Aksoy     | Trello panosunun güncellenmesi, toplantı videolarından not çıkarılması                                                                                                                  |
| OpenCode kodlama ajanı (Claude)                                | Lina Nassar     | Stok yönetimi modülünün kodlanması ve testleri                                                                                                                                          |
| OpenCode kodlama ajanı (ChatGPT)                               | Hussam Alsharif | Kişiler, zimmet / iade modülü, CR-1–CR-4 ve test senaryolarının hazırlanması                                                                                                            |
| OpenCode kodlama ajanı (Claude)                                | Hilana Nassar   | Saha, bakım ve arıza modüllerinin kodlanması ve testleri                                                                                                                                |

### Yapay zekânın kullanılmadığı / insan kararı olan işler

- Müşteri (MATRİS) ile yapılan toplantılar, kapsam kararları ve değişiklik taleplerinin kabulü ekip tarafından yürütülmüştür.
- Görev dağılımı, modül sınırları, iş kurallarının yorumlanması ve teslim kapsamı ekip kararıdır.
- Her pull request birleştirilmeden önce başka bir ekip üyesi tarafından incelenmiştir.

### Doğrulama

Yapay zekâ ile üretilen her çıktı birleştirilmeden önce şu yollarla denetlenmiştir:

- Otomatik testler: 2298 sunucu testi ve 693 arayüz testi (54 dosya, 02.01.2027), uçtan uca akış testleri dahil.
- Sürekli entegrasyon: her pull request'te üç CI işi (Python 3.12, Python 3.14, Frontend) başarılı olmadan birleştirme yapılmamıştır.
- Kod incelemesi: her PR en az bir ekip üyesi tarafından incelenmiştir.
- Elle test: TC-01–TC-08 senaryoları modül sahibi olmayan bir üye tarafından çalıştırılmış, 8/8 başarılı olmuştur.
- Gizli bilgi kuralı: parola, anahtar ve kişisel veriler yapay zekâ araçlarıyla paylaşılmamış ve depoya eklenmemiştir.

### Sorumluluk

Teslim edilen kodun, belgelerin ve kararların sorumluluğu ekip üyelerine aittir. Her üye kendi modülünün işleyişini ve kodunu açıklayabilecek durumdadır.

---

<a id="lisans"></a>

## Lisans

Bu proje Yazılım Laboratuvarı I dersi kapsamında geliştirilmiştir ( DiamondCode ).
