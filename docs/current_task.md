# Güncel görev

## Güncel aşama numarası
3.11 — Spotify API Entegrasyonu ve Film Müziklerinin İlişkilendirilmesi. Tamamlandı. Kullanıcı bu kapsamı ve sınırlı canlı kontrolü onayladı. [3.10 kapanışı](progress.md) korunuyor.

## Görevin amacı
Film müziği adayları ve Spotify bağlantıları toplamak.

## Öğrenilecek teknik kavramlar
OAuth Client Credentials, geçici token, ISRC, katalog kimliği ve hız sınırı.

## Alt görevler
- [x] Proje hafızasını ve kapsamı güncelle.
- [x] Resmî erişim koşullarını ve Client Credentials akışını doğrula.
- [x] SpotifyClient arama ve detay metotlarını geliştir.
- [x] SpotifyExtractor kaynak alanlarını ve eksik verileri yönet.
- [x] Film müziği adaylarını ve ISRC kanıtını ayır.
- [x] Spotify bağlantılarını tür ve kimlikle denetle.
- [x] Config ve ortam ayarlarını doğrula.
- [x] Çevrimdışı testleri ve regresyon kontrollerini çalıştır.
- [x] Dört film için sınırlı canlı doğrulama yap ve sonucu kaydet.
- [x] Türkçe teknik belgeyi oluştur.
- [x] Sonuçları proje hafızasına işle.

## Kullanıcının gerçekleştireceği işlemler
Sonucu değerlendir ve bir sonraki aşamayı ayrıca onayla.

## Codex'in gerçekleştireceği işlemler
Listelenen görevleri sırayla gerçekleştir ve raporla. Transform, yükleme ve arayüz kapsam dışı.

## Değiştirilebilecek dosyalar
Spotify istemcisi, extractor, testleri ve marker kaydı, Config, yerel ortam ve şablonu, Spotify belgesi ve altı proje hafızası belgesi.

## Test senaryoları
Token ömrü, hatalar, güvenlik, arama, eksikler, yanlış adaylar, bağlantılar ve dört film.

## Tamamlanma kriterleri
Çevrimdışı testler geçmeli. Erişim durumunu, canlı kanıtları ve kısıtları belgele.

## Kullanıcı onayı gerektiren işlemler
Kapsam dışı işler ve sonraki aşama. 3.12’den itibaren öğretici modda her adımda kullanıcıyı bekle. 3.12 sonrasında onaysız talimat oluşturma veya değiştirme.

16 Aralık 2026 · 1.054 test geçti, 7 atlandı. Canlı kontrol 13 başarılı istek. 3.12 başlatılmadı.
