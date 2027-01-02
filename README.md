# STETS - Spor Tesisi ve Ekipman Takip Sistemi

Tek bir spor tesisi kompleksinin ekipman, stok, zimmet, saha, bakım ve arıza işlerini tek yerden yöneten web tabanlı bir uygulama.

[![CI](https://github.com/SoDiablo/Stets/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/SoDiablo/Stets/actions/workflows/ci.yml)

<a id="cevrimici-demo"></a>

## Çevrim içi demo

Sistemin çalışan bir sürümü, demo verisiyle birlikte çevrim içi olarak denenebilir:

**Adres:** https://stets.up.railway.app

| Rol             | E-posta                | Ne görülebilir                                                   |
| --------------- | ---------------------- | ---------------------------------------------------------------- |
| Yönetici        | `yonetici@stets.local` | Tüm ekranlar, kullanıcı yönetimi, denetim kayıtları              |
| Depo Sorumlusu  | `depo@stets.local`     | Ürünler, stok hareketleri, kişiler, zimmet ve iade, hurda onayı  |
| Teknik Personel | `teknik@stets.local`   | Sahalar, bakım planları ve kayıtları, arıza takibi, hurda talebi |

**Parola:** Üç hesap aynı parolayı kullanır. Parola güvenlik nedeniyle depoda paylaşılmaz; ders sorumlularına ve müşteri grubuna ayrıca iletilmiştir.

**Önerilen kısa tur (5 dakika):**

1. **Yönetici** ile giriş yapın: dashboard'daki altı göstergeyi ve uyarıları görün.
2. **Depo Sorumlusu** ile: Stok Yönetimi → bir ürüne stok girişi yapın; Zimmet / İade → bir kişiye zimmet verin ve sağlam iade alın.
3. **Teknik Personel** ile: Arıza Takibi → onarımdaki arızayı "Çözüldü" yapın; Bakım & Onarım → gecikmiş plana bakım kaydı girin.
4. **Yönetici** ile: Raporlar → bir raporu PDF veya Excel olarak indirin; Denetim Kayıtları → yaptığınız işlemleri görün.

**Bilinmesi gerekenler:**

- Tüm veriler **kurgusaldır**; gerçek kişi veya kurum bilgisi içermez.
- Demo herkese açık bir test ortamıdır; yapılan değişiklikler kalıcıdır ve demo verisi zaman zaman sıfırlanabilir.
- Demo verisindeki tarihler yüklendiği güne göre oluşturulur (ör. "yarın teslim" olan zimmet ertesi gün gecikmiş görünür).
- API belgeleri: https://stets.up.railway.app/api/docs
- Barındırma: Railway (tek servis: API + arayüz, MySQL veritabanı). Kurulum adımları: [docs/DEPLOY.md](docs/DEPLOY.md).
- Bu ortam geçicidir ve ders değerlendirmesinden sonra kapatılabilir.

<a id="icindekiler"></a>

## İçindekiler

1. [Çevrim içi demo](#cevrimici-demo)
2. [Proje hakkında](#proje-hakkinda)
3. [Ekip ve sorumluluklar](#ekip)
4. [Kapsam (MVP)](#kapsam)
5. [Roller ve yetkiler](#roller)
6. [Özellikler](#ozellikler)
7. [İş süreçleri](#is-surecleri)
8. [Teknoloji yığını](#teknoloji)
9. [Mimari](#mimari)
10. [Klasör yapısı](#klasor-yapisi)
11. [Kurulum](#kurulum)
12. [Demo hesapları ve demo verisi](#demo)
13. [Kullanım kılavuzu](#kullanim)
14. [API](#api)
15. [Testler](#testler)
16. [CI (Sürekli entegrasyon)](#ci)
17. [Geliştirme süreci](#gelistirme)
18. [Proje yönetimi](#proje-yonetimi)
19. [Müşteri toplantıları ve değişiklik talepleri](#toplantilar)
20. [Güvenlik notları](#guvenlik)
21. [Bilinen sınırlamalar](#sinirlamalar)
22. [Sorun giderme](#sorun-giderme)
23. [Ekran görüntüleri](#ekran-goruntuleri)
24. [Yapay zekâ kullanım beyanı](#yapay-zeka)
25. [Lisans](#lisans)

---

<a id="proje-hakkinda"></a>

## Proje hakkında

**Problem.** Spor tesislerinde ekipman, stok, zimmet ve saha bakımı çoğu zaman kâğıt üzerinde veya dağınık tablolarla izlenir. Hangi ekipmanın kimde olduğu, hangi ürünün azaldığı, hangi sahanın bakıma girmesi gerektiği ve hangi arızanın çözülmediği tek bakışta görülemez.

**Amaç.** STETS bu bilgileri tek bir sistemde toplar: stok hareketleri, kişilere verilen zimmetler ve iadeleri, sahaların durumu, periyodik bakımlar ve arıza/onarım süreci. Kritik durumlar (düşük stok, gecikmiş iade, yaklaşan veya geciken bakım) sistem içinde otomatik uyarı olarak gösterilir.

**Kapsam bilgileri:**

- Tek bir spor tesisi kompleksi için tasarlanmıştır (çoklu tesis yoktur).
- Web tabanlıdır; tarayıcıdan kullanılır.
- Arayüz Türkçedir.

**Gereksinimler ve geliştirme.** Yazılım gereksinim belirtimi (SRS) **MATRİS** grubu tarafından hazırlanmıştır; sistem **Diamond Code** ekibi tarafından geliştirilmiştir. SRS bu depoda bulunmaz; gereksinim kodları (FR-xx, BR-xx, NFR-xx) bu belgedeki numaralandırmayı izler. Kapsam, 10.12.2026 tarihli Kapsam Onay Dokümanı ve 14.12.2026 toplantısındaki değişiklik talepleriyle belirlenmiştir.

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

**Müşteri grubu: MATRİS**

| Ad Soyad          | Rol                                   |
| ----------------- | ------------------------------------- |
| Batın Emirhan Taş | Müşteri grubu üyesi                   |
| Caner Kurt        | Müşteri grubu üyesi                   |
| Mert Ateş         | Müşteri grubu üyesi (iletişim kişisi) |
| Yiğithan Alptekin | Müşteri grubu üyesi                   |

---

<a id="kapsam"></a>

## Kapsam (MVP)

MVP **39 gereksinimden** oluşur: Kapsam Onay Dokümanında (10.12.2026) onaylanan 35 gereksinim ve 14.12.2026 toplantısında MVP'ye geri alınan 4 madde (CR-1–CR-4). Tüm maddelerin durumu **Tamamlandı**'dır. PR ve issue numaraları GitHub deposundaki kayıtlardır.

### Kimlik doğrulama ve yetkilendirme

| Kod   | Gereksinim                                                           | Durum      | PR / Issue |
| ----- | -------------------------------------------------------------------- | ---------- | ---------- |
| FR-01 | E-posta ve parola ile giriş                                          | Tamamlandı | PR #4      |
| FR-02 | 3 hatalı girişten sonra hesabın 15 dakika kilitlenmesi               | Tamamlandı | PR #4      |
| FR-03 | Her ekran ve işlemin role göre yetkilendirilmesi                     | Tamamlandı | PR #4      |
| FR-04 | Yöneticinin kullanıcı oluşturması, rol ataması, hesabı pasife alması | Tamamlandı | PR #8      |

### Stok yönetimi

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

### Zimmet ve iade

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

### Saha yönetimi

| Kod   | Gereksinim                                                                    | Durum      | PR / Issue           |
| ----- | ----------------------------------------------------------------------------- | ---------- | -------------------- |
| FR-23 | Saha/tesis tanımlama (ad, tür, konum, kapasite, zemin tipi)                   | Tamamlandı | PR #41 (#17)         |
| FR-24 | Saha durumunun tutulması (Kullanıma Açık, Bakımda, Arızalı, Kullanıma Kapalı) | Tamamlandı | PR #41 (#17)         |
| FR-25 | Saha durumunun gerekçeyle değiştirilmesi ve geçmişin saklanması               | Tamamlandı | PR #41 (#17)         |
| FR-26 | Bakımda veya arızalı sahaların kullanıma uygun listelenmemesi                 | Tamamlandı | PR #41, PR #77 (#50) |

### Bakım

| Kod   | Gereksinim                                                             | Durum      | PR / Issue     |
| ----- | ---------------------------------------------------------------------- | ---------- | -------------- |
| FR-27 | Bakım türü ve periyodu içeren bakım planı                              | Tamamlandı | PR #55 (#18)   |
| FR-28 | Sonraki bakım tarihinin otomatik hesaplanması                          | Tamamlandı | PR #55 (#18)   |
| FR-29 | Yapılan bakımın tarih, işlem, malzeme, süre ve notlarla kaydı          | Tamamlandı | PR #73 (#19)   |
| FR-30 | 3 gün kala "Bakım Yaklaşıyor", tarih geçince "Bakım Gecikti" uyarısı   | Tamamlandı | PR #75 (#20)   |
| FR-31 | Bakım geçmişinin tarih aralığı ve türe göre filtrelenmesi              | Tamamlandı | PR #73 (#19)   |
| FR-32 | Saha dışı tesisler ve seri numaralı ekipmanlar için bakım/onarım kaydı | Tamamlandı | PR #73, PR #81 |

### Arıza ve onarım

| Kod   | Gereksinim                                                            | Durum      | PR / Issue                 |
| ----- | --------------------------------------------------------------------- | ---------- | -------------------------- |
| FR-33 | Her rolün ekipman veya saha için arıza bildirimi oluşturması          | Tamamlandı | PR #76 (#21)               |
| FR-34 | Açık → İncelemede → Onarımda → Çözüldü / Hurda durum akışı            | Tamamlandı | PR #76 (#21)               |
| FR-35 | Arızalı miktarın kullanılabilir stoktan ayrılması ve zimmetlenememesi | Tamamlandı | PR #76 (#22)               |
| FR-36 | Onarımda stoğa geri alma, hurda kararında stoktan düşme (CR-4)        | Tamamlandı | PR #76 (#22), PR #91 (#87) |
| FR-37 | Arızalı ve kullanılamaz ekipmanların güncel listesi (CR-2)            | Tamamlandı | PR #89 (#85)               |

### Dashboard ve denetim

| Kod   | Gereksinim                                               | Durum      | PR / Issue                 |
| ----- | -------------------------------------------------------- | ---------- | -------------------------- |
| FR-38 | Dashboard'da altı gösterge                               | Tamamlandı | PR #33 (#28)               |
| FR-42 | Kritik işlemlerin denetim kaydı olarak saklanması (CR-3) | Tamamlandı | PR #90 (#86), PR #98 (#94) |

> **CR (14.12):** Kapsam Onay Dokümanında BR-09, FR-36, FR-37 ve FR-42 sonraki sürüme bırakılmıştı. MATRİS 14.12.2026'daki ilk toplantıda bu ertelemeyi kabul etmedi. Bu dört madde CR-1–CR-4 olarak MVP'ye alındı ve aynı gün `main` dalına birleştirildi (PR #88–#91). Ayrıntılar: [Müşteri toplantıları ve değişiklik talepleri](#toplantilar).

### MVP dışında olup tamamlananlar

Kapsam Onay Dokümanında sonraki sürüme bırakılan bazı maddeler teslimden önce tamamlandı:

| Kod              | Gereksinim                                                                    | Durum      | PR / Issue     |
| ---------------- | ----------------------------------------------------------------------------- | ---------- | -------------- |
| FR-39            | Stok durumu, stok hareketleri, bakım ve zimmet raporları                      | Tamamlandı | PR #100 (#96)  |
| FR-40            | Raporların tarih aralığı, kategori, saha ve kişi filtreleriyle çalıştırılması | Tamamlandı | PR #100 (#96)  |
| FR-41            | Raporların PDF ve Excel (.xlsx) olarak dışa aktarılması                       | Tamamlandı | PR #100 (#96)  |
| FR-05 (1. kısım) | Kullanıcının kendi parolasını değiştirmesi                                    | Tamamlandı | PR #102 (#101) |

### Ertelenen

| Kod              | Gereksinim                              | Gerekçe                                                                                                           |
| ---------------- | --------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| FR-05 (2. kısım) | E-posta bağlantısı ile parola sıfırlama | E-posta sunucusu kurulumu ve yapılandırması gerektirir. Şimdilik parolasını unutan kullanıcı yöneticiye başvurur. |

---

<a id="roller"></a>

## Roller ve yetkiler

Sistemde üç rol vardır: **Yönetici**, **Depo Sorumlusu** ve **Teknik Personel**.

- Zimmet alan personel ve sporcular sistemde **kişi** olarak kayıtlıdır; giriş yapmazlar.
- Kendi kendine kayıt (self sign-up) yoktur. Kullanıcıları yalnızca Yönetici oluşturur (FR-04, BR-17).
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

---

<a id="ozellikler"></a>

## Özellikler

Ekran adları uygulamanın sol menüsündeki adlarla aynıdır.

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

- Teknik Personel bakım türü (biçme, havalandırma, gübreleme, sulama, çim ekimi, ilaçlama) ve periyodu içeren bakım planları oluşturur.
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

### Dashboard ve Bildirimler

- Genel Bakış ekranında altı gösterge vardır: Toplam Ürün, Düşük Stok, Aktif Zimmet, Gecikmiş İade, Açık Arıza, Yaklaşan Bakım.
- "Son Bildirimler" kartı, rolün görebildiği açık uyarıları (düşük stok, gecikmiş iade, yaklaşan ve geciken bakım) gösterir.
- Göstergeler her 60 saniyede bir yenilenir.
- Gecikmiş zimmet ve bakım kontrolleri her gün otomatik çalışır; uygulama başlarken de bir kez çalıştırılır.
- Bildirimler yalnızca sistem içindedir; e-posta veya SMS gönderilmez.

![Dashboard - Yönetici](docs/images/screenshots/02-dashboard-yonetici.png)

![Dashboard - Depo Sorumlusu](docs/images/screenshots/03-dashboard-depo.png)

![Dashboard - Teknik Personel](docs/images/screenshots/04-dashboard-teknik.png)

### Raporlar

- Dört rapor türü vardır: Stok Durumu, Stok Hareketleri, Zimmetler, Bakım. Her rol yalnızca kendi rapor türlerini görür.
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
- **Zamanlayıcı.** Günlük işler (gecikmiş zimmetlerin işaretlenmesi, bakım uyarıları) API süreci içinde APScheduler ile Europe/Istanbul saatine göre çalışır ve uygulama başlarken bir kez daha çalıştırılır. Bu nedenle API **tek süreç** (tek worker) olarak çalıştırılmalıdır.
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
│   │   ├── modules/             İş modülleri: auth, users, inventory, assignments, facilities, dashboard, reports, audit
│   │   ├── demo/                Sunum için demo verisi (python -m app.demo)
│   │   ├── seed.py              Roller, demo kullanıcıları ve kategoriler (python -m app.seed)
│   │   └── main.py              Uygulama girişi, modüllerin ve zamanlayıcının kaydı
│   ├── migrations/              Alembic şema geçişleri (0001-0003)
│   ├── tests/                   pytest testleri (modül başına bir klasör + integration)
│   ├── alembic.ini              Alembic ayarı
│   ├── pyproject.toml           Ruff ve pytest ayarları
│   ├── requirements.txt         Çalışma bağımlılıkları
│   └── requirements-dev.txt     Geliştirme ve test bağımlılıkları
├── frontend/                    React / TypeScript arayüzü
│   ├── src/
│   │   ├── app/                 Kabuk: yönlendirme, menü, üst çubuk, oturum ve rol korumaları
│   │   ├── features/            Ekranlar: auth, dashboard, inventory, assignments, facilities, maintenance, faults, reports, audit, users, settings
│   │   ├── shared/              Ortak UI bileşenleri, API istemcisi, Türkçe etiketler, yetki tablosu
│   │   └── test/                Test yardımcıları
│   ├── package.json             Bağımlılıklar ve npm komutları
│   └── vite.config.ts           Vite ayarı ve /api proxy'si
├── docker/mysql/init/           MySQL ilk açılışta test veritabanını oluşturan betik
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

Aşağıdaki elle kurulum adımları ana yöntem olarak geçerlidir; betikler aynı adımları otomatikleştirir.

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

| Komut                                       | Ne yapar                                                                                                                  |
| ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `alembic upgrade head`                      | Veritabanı şemasını oluşturur veya günceller                                                                              |
| `python -m app.seed`                        | Rolleri, üç demo kullanıcısını ve kategorileri ekler; tekrar çalıştırılabilir                                             |
| `python -m app.demo`                        | Sunum için demo verisini yükler (yalnızca ürün olmayan bir veritabanında); `python -m app.demo --check` adımları listeler |
| `uvicorn app.main:app --reload --port 8000` | API'yi 8000 portunda başlatır; terminal açık kalır                                                                        |

`alembic` veya `uvicorn` komutu bulunamazsa aynı komutları Python üzerinden çalıştırın:

```bash
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```

Denetim: http://localhost:8000/api/v1/health adresi `{"status":"ok"}` döndürmelidir. Swagger arayüzü: http://localhost:8000/api/docs.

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

Hesaplar kurgusaldır ve yalnızca geliştirme ve sunum içindir. Üç hesabın parolası, `.env` dosyanızdaki **`APP_DEMO_PASSWORD`** değeridir.

| Rol             | E-posta                | Ad Soyad      |
| --------------- | ---------------------- | ------------- |
| Yönetici        | `yonetici@stets.local` | Ayşe Yılmaz   |
| Depo Sorumlusu  | `depo@stets.local`     | Ahmet Demir   |
| Teknik Personel | `teknik@stets.local`   | Zeynep Arslan |

`python -m app.demo` tüm kayıtları uygulamanın kendi service fonksiyonlarıyla oluşturur; stok rakamları, hareketler, uyarılar ve denetim kayıtları bir kullanıcının yapacağı işlemlerle aynıdır. İkinci kez çalıştırıldığında yeni kayıt eklemez.

| Kayıt       | Adet | Ayrıntı                                                                                               |
| ----------- | ---- | ----------------------------------------------------------------------------------------------------- |
| Kullanıcı   | 3    | Her rol için bir hesap                                                                                |
| Kategori    | 6    | Krampon, Top, Forma, Antrenman Malzemesi, Aksesuar, Tekstil                                           |
| Ürün        | 8    | Biri minimum stokta (Voleybol Topu), biri seri numaralı (Kaleci Eldiveni), biri stoksuz (Maç Forması) |
| Kişi        | 5    | 3 sporcu, 2 personel                                                                                  |
| Saha        | 3    |                                                                                                       |
| Bakım planı | 3    | Biri 2 gün içinde, biri gecikmiş                                                                      |
| Bakım kaydı | 2    |                                                                                                       |
| Zimmet      | 6    | 3 açık (1'i gecikmiş), 3 kapalı (Sağlam, Hasarlı, Kayıp iade)                                         |
| Arıza       | 3    | Depoda 2 arıza (Onarımda, Çözüldü) ve hasarlı iadenin açtığı 1 arıza (Açık)                           |

Temiz bir sıfırlamadan sonra dashboard şu değerleri gösterir (15.12.2026'da test veritabanında doğrulandı):

| Gösterge       | Değer          |
| -------------- | -------------- |
| Toplam Ürün    | 8              |
| Düşük Stok     | 2              |
| Aktif Zimmet   | 3              |
| Gecikmiş İade  | 1              |
| Açık Arıza     | 2              |
| Yaklaşan Bakım | 2 (1 gecikmiş) |

Demo tarihleri yükleme gününe göre hesaplanır; demo verisi yüklendikten sonraki günlerde gecikme ve bakım sayıları değişebilir.

![Giriş ekranı](docs/images/screenshots/01-giris.png)

---

<a id="kullanim"></a>

## Kullanım kılavuzu

Adımlar, sağ sütundaki rolle giriş yapıldığını varsayar.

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

1. **Raporlar** ekranını açın ve rapor türünü seçin (Stok Durumu, Stok Hareketleri, Zimmetler, Bakım).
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
- Toplam 45 yol (path) vardır.

| Grup             | Yol                                                                          | Başlıca işlemler                                                                 |
| ---------------- | ---------------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| Kimlik doğrulama | `/auth`                                                                      | `login`, `logout`, `me`, `password/change`                                       |
| Kullanıcılar     | `/roles`, `/users`                                                           | Rol listesi, kullanıcı ekleme, düzenleme, durum (pasife alma)                    |
| Kategoriler      | `/categories`                                                                | Liste, ekleme, ad değiştirme                                                     |
| Ürünler          | `/equipment`                                                                 | Liste, ekleme, düzenleme, durum, ürünün hareketleri                              |
| Stok hareketleri | `/stock-movements`                                                           | Hareket listesi, giriş / çıkış / düzeltme                                        |
| Kişiler          | `/persons`                                                                   | Liste, ekleme, düzenleme, durum, kişinin zimmetleri, yönetici istisnası          |
| Zimmetler        | `/assignments`                                                               | Liste, detay, zimmet verme, iade (`/returns`)                                    |
| Sahalar          | `/facilities`                                                                | Liste, detay, ekleme, düzenleme, durum değiştirme, durum geçmişi                 |
| Bakım planları   | `/maintenance-plans`                                                         | Liste, ekleme, düzenleme                                                         |
| Bakım kayıtları  | `/maintenance-records`                                                       | Liste, ekleme                                                                    |
| Arızalar         | `/faults`                                                                    | Liste, bildirme, durum geçişi, kullanılamaz ekipmanlar, hurda talebi, onay / ret |
| Dashboard        | `/dashboard/summary`                                                         | Altı gösterge ve açık uyarılar                                                   |
| Raporlar         | `/reports/{stock-status,stock-movements,equipment-usage,maintenance,collections}/export` | PDF veya Excel dosyası                                                           |
| Denetim          | `/audit-logs`                                                                | Denetim kayıtları (yalnızca Yönetici)                                            |
| Sağlık           | `/health`                                                                    | Sürüm, veritabanı ve zamanlayıcı durumu (oturum gerekmez; `/api/health` de olur) |
| KVKK             | `/privacy`, `/me/data`, `/me/erasure-requests`                               | Metin sürümü, verilerim, silme talebi, onay / ret                                |
| Güvenli silme    | `/records`                                                                   | Silinebilecek kayıtlar, kullanılmamış kaydı silme (yalnızca Yönetici)            |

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

### Sonuçlar (16.12.2026)

| Kısım           | Sonuç                             |
| --------------- | --------------------------------- |
| Sunucu (pytest) | 965 test, 965 başarılı            |
| Arayüz (Vitest) | 29 dosyada 308 test, 308 başarılı |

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
- **E-posta ve SMS bildirimi yoktur.** Bildirimler yalnızca sistem içindedir (dashboard ve "Son Bildirimler" kartı).
- **Üst çubuktaki zil simgesi ve genel arama kutusu henüz çalışmaz;** tıklandığında "henüz kullanılamıyor" mesajı gösterilir. Açık uyarılar dashboard'da görülür.
- **Dashboard grafikleri** MVP dışında bırakıldı; dashboard altı gösterge ve uyarı listesinden oluşur.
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

- Otomatik testler: 965 sunucu testi ve 308 arayüz testi (29 dosya, 16.12.2026), uçtan uca akış testleri dahil.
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
