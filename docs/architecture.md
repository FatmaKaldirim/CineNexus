# CineNexus teknik mimarisi

16 Aralık 2026 · [Kararlar](decisions.md) · [Durum](progress.md)

## Çalışan veri toplama katmanı

```mermaid
flowchart LR
    API["TMDb, Open Library, Google Books, Wikidata, MusicBrainz, Spotify"] --> C["Kaynağa özel BaseClient alt sınıfları"]
    U["Config, retry, RateLimiter, güvenlik ve loglama"] --> C
    C --> E["Kaynak extractor bileşenleri"]
    I["Yerel IMDb TSV.GZ"] --> P["Pandas ve geçici dizin"]
    P --> E
    E --> R["Kaynağa özgü kayıtlar ve özetler"]
    R -.-> F["İzin verilen açık dosya yazımları"]
```

Oklar veri akışını veya yardımcı bileşen desteğini gösterir. Her kaynak bağımsız çağrılır. etl/config.py ayarları, etl/clients/base_client.py HTTP oturumu, URL, zaman aşımı ve hata sınırını sağlar. etl/utils ortak doğrulama, güvenli dosya işlemleri, hız ve tekrar denemelerini içerir. tests içinde sentetik adaptörler, tests/integration içinde isteğe bağlı gerçek erişim kontrolleri bulunur.

| Kaynak ve teknik belge | Veri birimi ve sınır |
|---|---|
| [TMDb](tmdb_integration.md) | Film, ekip, kişi ve listeler. Ek alanlar profile bağlı. |
| [IMDb](imdb_integration.md) | Basics ve Ratings yerel dosyaları tconst ile ilişkilendirilir. HTTP istemcisi gerekmez. |
| [Open Library](open_library_integration.md) | Work, Edition ve Author ayrı kalır. ISBN baskıya aittir. |
| [Google Books](google_books_integration.md) | Volume ve ISBN adayları. Baskı tarihi ilk yayın tarihi sayılmaz. |
| [Wikidata](wikidata_integration.md) | QID, özellik, dil ve beyanlar. P144 hedefi farklı türde olabilir. |
| [MusicBrainz](musicbrainz_integration.md) | Artist, recording, release-group ve release MBID ile ayrılır. |

SpotifyClient iki BaseClient taşıyıcısı ile token ve katalog trafiğini ayırır. [SpotifyExtractor](spotify_integration.md) geçici adaylar, ISRC kanıtı ve doğrulanmış bağlantılar sunar.

Zarflar kaynağa göre farklılaşır. Yaygın alanlar source, entity_type, source_id, fetched_at, data, status, quality_issues ve errors. Bir kayıt eksik alanlarla başarılı olabilir. Kısmi başarı ve kesilme bilgilerini kaynak belgesine göre incele. data/raw ve data/processed dizinlerinin varlığı kalıcı arşiv oluşturulduğunu göstermez.

## Hedef uygulama ve bağımlılıklar

Aşağıdaki diyagram kavramsal hedeftir. Kesikli oklar planlanan bağlantıları gösterir. Servis sınırları ve şemalar kesinleşmedi.

```mermaid
flowchart TD
    P["ETL Pipeline"] -.-> E["Mevcut Extract"]
    E -.-> T["Transform: temizlik, normalizasyon, eşleştirme, doğrulama"]
    T -.-> L["Load: PyMongo"]
    L -.-> D[("MongoDB")]
    D -.-> A["Veri analitiği"]
    D -.-> B["FastAPI"]
    A -.-> B
    A -.-> R["Öneri sistemi"]
    Y["İzinli verilerle yapay zekâ bileşenleri"] -.-> R
    R -.-> B
    M["Kullanıcı yönetimi"] -.-> B
    B -.-> F["React arayüzü"]
```

etl/transform altında validation ve calculations dosyaları iskelettir. etl/load içindeki mongodb_connection.py ve mongodb_loader.py ile etl/pipeline.py henüz işlevsel akış sunmuyor. MongoDB Compass kullanıcıyla yapılacak inceleme aracıdır. backend ve frontend içinde çalışan uygulama doğrulanmadı. FastAPI veri sunumu, React keşif arayüzü, kullanıcı yönetimi hesap ve tercih işlemleri için planlanıyor. Analitik, öneriler ve yapay zekâ için veri izinleri, yöntemler ve değerlendirme ölçütleri ayrıca ele alınacak. [Veri sözlüğü](data_dictionary.md) ve [eşleştirme taslağı](data_mapping.md) uygulama öncesi referanslardır.

## 4.1 — Salt okunur inceleme

[Profil modülü](data_profiling.md) yerel dosyaları veya açıkça etkinleştirilen sınırlı istemci yanıtlarını Pandas örneklerine dönüştürür. etl/transform/profiling.py ölçüm, profile_runner.py komut satırı ve kaynak seçimi sağlar. İsteğe bağlı JSON özetleri data/processed/profiles altında tutulur. Temizleme, kaynaklar arası birleştirme ve yükleme iskeletleri çalıştırılmaz.

## 4.2 — 16 Aralık 2026

cleaning_runner.py yerel parçaları veya açıkça seçilen canlı örnekleri cleaning.clean fonksiyonuna iletir. Çalışma kopyası, kabul ve inceleme tabloları bellekte kalır. İsteğe bağlı JSON yalnız toplu sonuçları içerir. [Ayrıntılar](missing_data_management.md)

## 4.3 — Tekrarlanan kayıtların temizlenmesi

plan parça konumlarını izler. deduplicate kabul ve inceleme tablolarını ayırır. [Rapor](deduplication.md)

## 4.4 — Tarih ve sayısal veri formatlarının standartlaştırılması

normalize özgün tabloyu, dönüştürülmüş görünümü, inceleme konumlarını ve sayaçları ayrı döndürür. Komut satırında yalnız toplu rapor saklanır. [Rapor](data_normalization.md)

## 4.5 — TMDb ve IMDb kayıtlarının ortak ID üzerinden eşleştirilmesi

Kaynaklar arası film eşleştirmesi bellekte yapılır. IMDbExtractor toplu tarama yapar. Yalnız sayaçlar yazılır. [Rapor](movie_matching.md)

## 4.6 — Film, oyuncu ve yönetmen ilişkilerinin oluşturulması

Bir film ve kişi arasındaki her kaynak görevi ayrı bağlantıdır. Ortak kişi profili ve filmografi sorguları bellekte tutulur. [Rapor](movie_person_relationships.md)

## 4.7 — Kitap uyarlamalarının eşleştirilmesi

Film ve eser çoktan çoğa bağlıdır. Baskı ve yazar kimlikleri ayrıdır. [Rapor](book_adaptation_matching.md)

## 4.8 — Film müziklerinin eşleştirilmesi

Film–albüm, baskı–kayıt ve filmde kullanım ayrı bağlantılardır. Canlı sorgular sınırlı ve isteğe bağlıdır. [Rapor](soundtrack_matching.md)

## 4.9 · 17 Aralık 2026

etl/transform/provider_matching.py birleşik filmlerden platform profilleri, zamanlı ülke gözlemleri ve teklif ilişkileri üretir. provider_matching_runner.py ağ erişimini açık seçime bağlar. [Doğrulama](provider_matching.md)

## 4.10 · 17 Aralık 2026

validation.validate birleşik katalog ve dört isteğe bağlı ilişki grafiğini bellekte değerlendirir. validation_runner yerel film örnekleriyle çalışır ve yalnız toplu sonuçları yazar. [Kontroller](validation.md)
