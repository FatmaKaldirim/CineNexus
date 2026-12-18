# CineNexus teknik mimarisi

17 Aralık 2026 · [Kararlar](decisions.md) · [Durum](progress.md)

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

## Uygulama ve bağımlılıklar

Düz oklar çalışan bileşenleri, kesikli oklar planlanan bağlantıları gösterir. Katalog analizleri FastAPI içinde çalışır. İleri analitik ayrı bir bileşen olarak planlanıyor.

```mermaid
flowchart TD
    P["etl.pipeline"] --> E["TMDb, Wikidata ve yerel IMDb"]
    E --> T["Kimlik eşleştirme, ilişkiler ve doğrulama"]
    T --> L["İzinli alanlar ve PyMongo"]
    L --> D[("Yerel cinenexus")]
    D -.-> A["İleri veri analitiği"]
    D --> B["FastAPI ve katalog analizleri"]
    A -.-> B
    A -.-> R["Öneri sistemi"]
    Y["İzinli verilerle yapay zekâ bileşenleri"] -.-> R
    R -.-> B
    M["Üyelik ve oturum yönetimi"] --> B
    M <--> D
    B --> F["React ve Tailwind CSS arayüzü"]
```

etl/transform/validation.py 4.10 denetimlerini gerçekleştirir. etl.pipeline sınırlı film uyarlaması profiliyle [yerel yüklemeyi](mongodb_load.md) çalıştırır. Kullanıcı yerel veritabanını MongoDB Compass ile oluşturdu. [FastAPI](backend.md) bu katalogdaki film, kişi, kitap ve müzik ilişkilerini okur. [React arayüzü](frontend.md) katalog bilgilerini gösterir. [Üyelik](membership.md) için iki ayrı koleksiyon kullanılır. Öneriler ve yapay zekâ için veri izinleri, yöntemler ve değerlendirme ölçütleri ayrıca ele alınacak. [Veri sözlüğü](data_dictionary.md) ve [eşleştirme taslağı](data_mapping.md) kaynak alanlarını açıklar.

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

## 5.2 · 17 Aralık 2026

5.1'de yerel cinenexus.movies oluşturuldu ve boş olduğu doğrulandı. 5.2'de 4.5–4.10 çıktıları için 18 mantıksal koleksiyon belirlendi. 5.2 sırasında bağlantı ve yükleme yapılmadı. [Koleksiyon tasarımı](mongodb_collections.md)

## 5.3 · 17 Aralık 2026

etl/load/mongodb_schema.py içindeki validators() her çağrıda 18 bağımsız $jsonSchema tanımı üretir. İçe aktarma ve tanım üretimi sunucu bağlantısı gerektirmez. 5.5 sırasında 18 tanım sunucuya uygulandı. [18 koleksiyonun şeması](mongodb_schema.md)

## 5.4–5.8 · 18 Aralık 2026

[Toplu katalog](mongodb_load.md) beş sıkıştırılmış IMDb arşivini tarar. Önce film seçimi yapılır, ardından Crew ve Principals ile kişi kimlikleri belirlenir. Name Basics yalnız bu kimlikler için çözülür. Wikidata bağlantıları isteğe bağlıdır. İşlenmiş yerel seçim ve tamamlanmış parti kimlikleri yeniden kullanılabilir. MongoDB içinde ilişki uçları ObjectId, dış kimlikler kendi kaynak biçimindedir. Kullanıcı koleksiyonları katalog akışının dışındadır.

### Ayrı canlı karşılaştırma akışı

[Komutlar ve veri akışı](mongodb_load.md) · Bağlantı ömrünü mongodb_connection, kurulum ve indeksleri mongodb_setup ile mongodb_indexes yönetir. catalogue mevcut kaynak ve dönüşüm modüllerini bir araya getirir. projection yalnızca doğrulanmış Wikidata alanlarını seçer. mongodb_loader yazmadan önce toplu kontrol yapar. mongodb_audit koleksiyonların tamamındaki referansları denetler. Çevrimiçi sorgular ve MongoDB yazımı ayrı seçeneklerdir.

## 6 · 17 Aralık 2026

[Uygulama fabrikası](../backend/main.py) başlangıçta yerel PyMongo bağlantısını açar ve kapanışta serbest bırakır. Eşzamanlı istekler aynı istemcinin bağlantı havuzunu paylaşır. Veritabanına erişen işlemler FastAPI'nin iş parçacıklarında çalışır. Katalog sorguları için sunucu zaman sınırı 4 saniyedir. [Veri erişim katmanı](../backend/storage.py) gereken alanları seçer ve referansları her koleksiyon için toplu çözer. [Pydantic modelleri](../backend/models.py) HTTP yanıtındaki alanları belirler.

[Film](../backend/movies.py), [kişi](../backend/people.py) ve [eser](../backend/works.py) uç noktaları aynı [parametre modellerini](../backend/queries.py) ve [sayfalama kodunu](../backend/listing.py) kullanır. [Arama](../backend/search.py) sonuçları MongoDB içinde birleştirilir. [Katalog analizleri](../backend/analytics.py) eksik gözlemleri ayrıca sayar. [Hata yanıtları](../backend/errors.py) veritabanı ve doğrulama ayrıntılarını istemciden gizler. [API kılavuzu](backend.md)

## 7 · 17 Aralık 2026

[React arayüzü](frontend.md) tarayıcıda çalışır. [App.jsx](../frontend/src/App.jsx) yönlendirmeyi, Layout ortak menü ve aramayı sağlar. Sayfalar [Resource](../frontend/src/Resource.jsx) üzerinden veri okur. [İstemci](../frontend/src/api.js) yalnızca izinli API yollarını kabul eder, sayfa değişince bekleyen isteği iptal eder ve 12 saniyelik zaman aşımı uygular. Tarayıcı isteklerini [Vite](../frontend/vite.config.js) hem geliştirmede hem önizlemede yerel FastAPI'ye iletir.

[Home](../frontend/src/Home.jsx) film, kitap ve albüm seçkilerini gösterir. [Discover](../frontend/src/Discover.jsx) ve [Filters](../frontend/src/Filters.jsx) ekranında filtreler ve sayfa numarası adres çubuğunda tutulur. [Movie](../frontend/src/Movie.jsx), [People](../frontend/src/People.jsx), [Books](../frontend/src/Books.jsx) ve [Music](../frontend/src/Music.jsx) kayıtlar arası gezinmeyi sağlar. [Search](../frontend/src/Search.jsx) altı katalog türünü tarar. Katalog işlemleri salt okunur. Aşama 8 ile eklenen üyelik akışı ayrı çalışır.

## 8 · 17 Aralık 2026

[Üyelik](membership.md) aynı FastAPI işleminin /api/v1/auth altında çalışan alt uygulamasıdır. [API](../backend/accounts/api.py), [istek modelleri](../backend/accounts/models.py) ve [hesap hizmetleri](../backend/accounts/service.py) katalog yanıtlarından ayrı çalışır. Başlangıçta ana uygulamanın yerel veritabanı bağlantısı paylaşılır. [Koleksiyonlar](../backend/accounts/schema.py) katalog yükleme ve dışa aktarma akışına dahil edilmez.

[React oturum sağlayıcısı](../frontend/src/account/Account.jsx) sayfa yenileme ve sekme değişimlerinde üyeliği sorgular. [Kayıt ve giriş formları](../frontend/src/account/Forms.jsx) ile [profil](../frontend/src/account/Profile.jsx) aynı [HTTP istemcisini](../frontend/src/account/client.js) kullanır. Çerez tarayıcıda, doğrulama ve yetkilendirme sunucuda yönetilir. Katalog erişimi anonim kalır.
