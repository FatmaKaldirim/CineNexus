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

etl/transform altında cleaning, normalization, matching, merging, validation ve calculations dosyaları iskelettir. etl/load içindeki mongodb_connection.py ve mongodb_loader.py ile etl/pipeline.py henüz işlevsel akış sunmuyor. MongoDB Compass kullanıcıyla yapılacak inceleme aracıdır. backend ve frontend içinde çalışan uygulama doğrulanmadı. FastAPI veri sunumu, React keşif arayüzü, kullanıcı yönetimi hesap ve tercih işlemleri için planlanıyor. Analitik, öneriler ve yapay zekâ için veri izinleri, yöntemler ve değerlendirme ölçütleri ayrıca ele alınacak. [Veri sözlüğü](data_dictionary.md) ve [eşleştirme taslağı](data_mapping.md) uygulama öncesi referanslardır.
