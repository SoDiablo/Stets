# Proje 3 – SRS v2.0 Onaylı Kapsam

MATRİS ile 30.12.2026 toplantısında sözlü olarak onaylanmıştır.

## Toplantı kararları

1. 4 rol: Yönetici, Depo Sorumlusu, Teknik Personel, Üye. Ayrı resepsiyon rolü yok; resepsiyon işlerini Teknik Personel yapar.
2. Üye kendi hesabını oluşturabilir; Yönetici ve Teknik Personel de üye hesabı açabilir; Depo Sorumlusu açamaz.
3. Telafi hakkı kullanıcının hesabına +1 saat hak olarak tanımlanır.
4. Soyunma odası arızaları Küçük/Büyük derecelidir; küçükte oda açık kalır, büyükte kapanır, varsa başka oda kullanılır, yoksa randevular ertelenir.
5. Takım yapısı bu kapsamda yoktur.
6. Süreçler olabildiğince otomatik olmalıdır (minimum insan iş yükü).
7. Abonelik bitişine 5 gün kala yenileme bildirimi; bitişten sonra 5 günlük ek süre; yenilenmezse abonelik kapanır ve yeniden kayıt gerekir.
8. Ekipman ön talebi bir talep kaydıdır; stokta varsa otomatik atanır; alan türüne göre azami adet vardır; Depo'ya not düşülebilir ve Depo adedi ayarlayabilir.
9. Sabit saat aboneliğinde dönemin randevuları tek seferde oluşturulur; o saat yalnızca aboneye ayrılır.
10. Online ödeme yoktur; yalnızca "Ödeme bekleniyor / Ödendi" durumu tutulur ve Yönetici veya Teknik Personel değiştirir; üye durumunu görür.
11. QR giriş-çıkış web uygulaması üzerinden yapılır. Üyenin iki seçeneği vardır: kapıdaki QR'ı okutmak (QR Okut) veya ekranda dinamik QR oluşturup kapı kamerasına göstermek (QR Oluştur). Kapı kamerası dizüstü web kamerasıyla çalışan "Kapı Okuyucu" sayfasıyla temsil edilir. Kapı kodlarını ve telefonu olmayan üyeler için erişim QR'larını Yönetici veya Teknik Personel oluşturur. Yalnızca uygun alanlarda (ör. tenis kortu, havuz, fitness) etkindir.
12. Mobil uygulama yoktur; her şey web üzerinden çalışır.
13. Bildirimler yalnızca sistem içidir; SMS ve e-posta yoktur.
14. Önceden kabul edilenler aynen geçerlidir: çok branşlı alanlar ve soyunma odaları, alan türüne göre bakım/hijyen, hurda onayının Depo Sorumlusuna geçmesi, zorunlu telefon, gecikme kuralının randevuya genişletilmesi, 6 saat iptal kuralı, 30 dakika erken giriş, çift giriş engeli, otomatik gelmeme, alternatif alan önerisi.

## İşler

| Kod    | Başlık                                                                 | Sorumlu                                           | Issue                                                |
| ------ | ---------------------------------------------------------------------- | ------------------------------------------------- | ---------------------------------------------------- |
| P3-00  | Proje 3 – Ana takip                                                    | SoDiablo                                          | [#113](https://github.com/SoDiablo/Stets/issues/113) |
| P3-F0  | Temel altyapı: yeni tablolar, Üye rolü ve modül arayüzleri             | SoDiablo                                          | [#114](https://github.com/SoDiablo/Stets/issues/114) |
| P3-K1  | Üye rolü, kayıt ve hesap oluşturma                                     | SoDiablo                                          | [#115](https://github.com/SoDiablo/Stets/issues/115) |
| P3-K2  | Üye paneli: Randevularım, Aboneliğim, Bildirimlerim                    | SoDiablo                                          | [#116](https://github.com/SoDiablo/Stets/issues/116) |
| P3-K3  | Bildirim merkezi (zil)                                                 | SoDiablo                                          | [#117](https://github.com/SoDiablo/Stets/issues/117) |
| P3-K4  | QR ile giriş-çıkış: QR Okut / QR Oluştur ve kapı okuyucu               | SoDiablo                                          | [#118](https://github.com/SoDiablo/Stets/issues/118) |
| P3-K5  | Dashboard güncellemesi                                                 | SoDiablo                                          | [#119](https://github.com/SoDiablo/Stets/issues/119) |
| P3-K6  | Demo verisi, README ve dağıtım                                         | SoDiablo                                          | [#120](https://github.com/SoDiablo/Stets/issues/120) |
| P3-H1  | Randevu çekirdeği: çalışma saatleri, boş saatler ve çakışmasız randevu | HUSSAM-ALSHARIF                                   | [#121](https://github.com/SoDiablo/Stets/issues/121) |
| P3-H2  | Randevu iptali, zorunlu telefon ve gecikme kuralı                      | HUSSAM-ALSHARIF                                   | [#122](https://github.com/SoDiablo/Stets/issues/122) |
| P3-H3  | Randevuda ekipman talep kaydı                                          | HUSSAM-ALSHARIF                                   | [#123](https://github.com/SoDiablo/Stets/issues/123) |
| P3-H4  | Giriş kuralları, gelmeme ve iade edilmeyen kiralık ekipman             | HUSSAM-ALSHARIF                                   | [#124](https://github.com/SoDiablo/Stets/issues/124) |
| P3-L1  | Abonelik türleri: Sınırsız, Paket ve Sabit Saat                        | Linassar                                          | [#125](https://github.com/SoDiablo/Stets/issues/125) |
| P3-L2  | Ödeme durumu                                                           | Linassar                                          | [#126](https://github.com/SoDiablo/Stets/issues/126) |
| P3-L3  | Abonelik yenileme, ek süre ve otomatik kapanma                         | Linassar                                          | [#127](https://github.com/SoDiablo/Stets/issues/127) |
| P3-L4  | Hurda onayının Depo Sorumlusuna geçmesi                                | Linassar                                          | [#128](https://github.com/SoDiablo/Stets/issues/128) |
| P3-L5  | Raporlar: randevu ve abonelik                                          | Linassar                                          | [#129](https://github.com/SoDiablo/Stets/issues/129) |
| P3-Hi1 | Çok branşlı alanlar ve soyunma odaları                                 | hilananassar                                      | [#130](https://github.com/SoDiablo/Stets/issues/130) |
| P3-Hi2 | Alan türüne göre bakım ve hijyen takibi                                | hilananassar                                      | [#131](https://github.com/SoDiablo/Stets/issues/131) |
| P3-Hi3 | Kapanış aralığı, otomatik erteleme, telafi hakkı ve alternatif alan    | hilananassar                                      | [#132](https://github.com/SoDiablo/Stets/issues/132) |
| P3-Hi4 | Soyunma odası arıza derecesi                                           | hilananassar                                      | [#133](https://github.com/SoDiablo/Stets/issues/133) |
| P3-T   | Entegrasyon ve uçtan uca testler                                       | SoDiablo, HUSSAM-ALSHARIF, Linassar, hilananassar | [#134](https://github.com/SoDiablo/Stets/issues/134) |
