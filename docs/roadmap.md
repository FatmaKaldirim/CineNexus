# CineNexus yol haritası

16 Aralık 2026 · [İlerleme](progress.md) · [Açık sorunlar](known_issues.md)

İşaretli kutu tamamlanan kapsamı gösterir. Açık kutuların durumu metinde belirtilir. Numaralar kullanıcı geçmişinden alınmıştır. Özgün planın doğrulanmayan bölümleri için numara atanmadı.

## Aşamaları uygulama kuralı

[Onay protokolünü](../AGENTS.md) izle. Mevcut numaraları, alt görevleri ve sıralarını koru. Aşamaları birleştirme veya atlama. Her oturumda yalnızca açıkça onaylanan aşamanın alt görevlerini başlamadan önce listele. Sırayla ilerle ve biten görevleri işaretle. Gerekli testler başarıyla tamamlanana kadar aşamayı açık tut. Sonuç raporunu sunup dur. Sonraki aşama için açık onay bekle.

3.12’den itibaren her alt görevi ayrı açıkla. Kullanıcı uygulamayı tamamlayana kadar bekle ve sonucu birlikte kontrol etmeden sonraki alt göreve geçme.

## Hazırlık

- [x] 1 — Proje hazırlığı. Çalışma dizini, geliştirme ortamı ve Git temeli.
- [x] 2 — Veri kaynaklarının hazırlanması. 1’e bağlı. Erişim araştırması, örnek sorgular, sözlük ve eşleştirme taslağı. Kaynak denemeleri ile üretim entegrasyonlarını ayrı değerlendir.

## 3 — ETL geliştirme

- [ ] Devam ediyor. 2’ye bağlı. Kaynak toplama, dönüşüm ve yükleme.
  - [x] 3.1 — ETL klasör ve dosya iskeleti.
  - [x] 3.2 — Merkezi Config ve ortam yönetimi. 3.1’e bağlı.
  - [x] 3.3 — Ortak HTTP istemcisi. 3.2’ye bağlı.
  - [x] 3.4 — Hata, log, retry ve hız kontrolü. 3.3 üzerine kurulu.
  - [x] 3.5 — TMDb film, kişi ve listeleri. Ortak HTTP altyapısı.
  - [x] 3.6 — IMDb yerel arşivlerini Pandas ile parçalı okuma. Yerel dosya ve yapılandırma gerekir.
  - [x] 3.7 — Open Library eser, baskı, yazar ve ISBN toplama. Kod tamamlandı. Tam canlı tekrar açık.
  - [x] 3.8 — Google Books Volume ve ISBN adayları. 3.7 ISBN yardımcılarını kullanır.
  - [x] 3.9 — Wikidata SELECT şablonları ve açık ilişkiler. HTTP altyapısını kullanır.
  - [x] 3.10 — MusicBrainz. Ortak HTTP altyapısına bağlı. Tam çevrimdışı koşuda 1.021 test geçti, 6 test atlandı.
    - [x] Arama, MBID detayları, aday toplama ve sınırlı canlı doğrulama.
    - [x] Toplu MBID sorgulaması.
    - [x] Toplu çalışma özeti.
    - [x] Kaynağa özgü kalite kontrolleri.
    - [x] Kapsamlı çevrimdışı testler ve sonuç kaydı.
  - [x] 3.11 — Spotify API Entegrasyonu ve Film Müziklerinin İlişkilendirilmesi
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
  - [ ] 3.12 — Başlanmadı. Kaynak toplama sonrasında kullanıcıyla Pandas uygulamalarına başla.

## Öğrenme ve sonraki kapsam

3.11 dahil kaynak entegrasyonlarını Codex istek üzerine uygulayabilir. 3.12 itibarıyla kullanıcı Pandas ile veri temizleme, normalizasyon, eşleştirme ve birleştirmeyi uygulayarak öğrenecek. NumPy, MongoDB, PyMongo ve MongoDB Compass aşamalarına da aktif katılacak. Her adımı açıkla, denemesine fırsat ver, birlikte değerlendir. Kullanıcı açıkça istemedikçe tüm kodu otomatik yazıp tamamlamaktan kaçın.

Aşağıdaki işler için özgün aşama numaraları ve ayrıntılı sıra doğrulanmadı. Bağımlılıklar teknik önkoşulları gösterir.

- [ ] Kaynak örnekleriyle dönüşüm, kalite, ortak model ve eşleştirme uygulamaları.
- [ ] Doğrulanmış modelle MongoDB yükleme, indeksler, ETL yürütme ve güncelleme.
- [ ] Veri erişimine bağlı FastAPI, kullanıcı yönetimi ve React arayüzü.
- [ ] İzinli, doğrulanmış verilerle analitik, keşif, öneri ve yapay zekâ özellikleri.

Her geçiş kullanıcı onayı gerektirir.

