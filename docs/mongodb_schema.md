# 5.3 — CineNexus MongoDB şeması

17 Aralık 2026 · [Uygulanan yükleme ve doğrulama](mongodb_load.md) · [Koleksiyon tasarımı](mongodb_collections.md) · [Python tanımı](../etl/load/mongodb_schema.py) · [Testler](../tests/test_mongodb_schema.py)

## Sözlük ve dönüşüm sonuçları arasındaki farklar

| Kaynak | Şema kararı |
|---|---|
| 4.5 filmler | Sözlükte zorunlu görünen tmdb_id tek başına yeterli olmaz. Yalnız IMDb kaydına izin verilir. İki kaynak kimliğinden en az biri gerekir. Süre dakika cinsinden runtime_minutes alanıdır. Puan ve oylar ratings, finans değerleri financials içinde tutulur. |
| 4.6 kişiler | Bir kişinin farklı rolleri ayrı görevlerdir. TMDb credit_id eksik olabilir. Dönüşümün relationship_id değeri korunur. |
| 4.7 kitaplar | Eser ve yazar için Wikidata veya Open Library kimliği kullanılabilir. ISBN baskıya aittir. Dönüşümdeki isbn13 dizisi korunur. Eksik ad ve başlıklar tahmin edilmez. |
| 4.8 müzik | Albüm grubu, baskı ve kayıt ayrı kimlik taşır. Parça belirli bir baskıdaki yerleşimdir. Sıra numarası eksikse kaynak sırasını tutan sequence kullanılır. Albüm ile filmde duyulan kayıt için farklı kanıt gerekir. |
| 4.9 platformlar | Sayısal provider_id profilin dış kimliğidir. Teklif, dahili sağlayıcı ve gözlem referanslarını taşır. Bölge ve zaman gözlemde kalır. |
| 4.10 özet | Yalnız doğrulama özeti ve çalışma kimliği planlanır. Dönüşümün utc değeri observed_at olur. run_id çalışma bağlamından gelir. Serbest hata metni, satır dökümleri ve ham kaynaklar dışarıda kalır. |

## Ortak kurallar

[MongoDB $jsonSchema söz dizimine](https://www.mongodb.com/docs/manual/reference/operator/query/jsonSchema/) göre hazırlanmış doğrulayıcıları bellekte görmek için aşağıdaki örneği kullanabilirsin. Fonksiyon sunucuya bağlanmaz.

```python
from etl.load.mongodb_schema import validators

movie_schema = validators()["movies"]["$jsonSchema"]
print(movie_schema["required"])
```

Aşağıdaki 17 içerik koleksiyonunda ortak alanlar şunlardır. `etl_logs` kendi alanlarını kullanır.

| Alan | BSON tipi | Kural |
|---|---|---|
| _id | objectId | Zorunlu MongoDB belge kimliği |
| created_at, updated_at | date | Zorunlu UTC oluşturma ve değişiklik zamanları |
| sources | array[string] | Zorunlu, benzersiz ve boş olmayan kaynak adları. tmdb, imdb, wikidata, open_library, musicbrainz |
| fetched_at | date | İsteğe bağlı UTC edinim zamanı |

Dahili bağlantılar hedef belgenin `_id` değerini taşır. Örneğin oyuncunun TMDb numarası 42 ise `people.tmdb_id` sayısal 42 olur. `movie_credits.person_id` aynı kişinin MongoDB ObjectId değerini taşır. Kaynak kimliği veya `person:tmdb:42` dizesi doğrudan bu alana yazılamaz. `sources` alanına dönüşümdeki ham sözlük yerine sadece izinli kaynak adları alınır.

- Her nesne tanımlı alanlarla sınırlıdır. Bilinmeyen isteğe bağlı alanı atla. Açık `null`, boş metin ve boş diziler geçersizdir. Eksik zorunlu değerler incelemeye ayrılır. Başlık veya kimlik uydurulmaz.
- Yıl 1–9999, oy sayısı ve tutar sıfır veya daha büyük, puan 0–10 aralığındadır. Kaynak sayısal kimlikleri ve film süresi pozitif tam sayıdır. Dizi sınırları şemada belirtilir. Aşan veriler sessizce kesilmez.
- Tam film ve kişi tarihleri UTC gün başlangıcında BSON date olarak temsil edilir. Kitap ve albüm tarihlerinde kısmi hassasiyet YYYY, YYYY-MM veya YYYY-MM-DD metniyle korunur. Gerçek takvim geçerliliği ayrıca sınanır.
- Verinin kaynağının izinli olduğuna ilişkin karar şemanın dışındadır. Spotify ve Google Books yanıtları, serbest hata metinleri, token alanları ve ham arşivler için yer ayrılmadı. Bekleyen hak kontrolleri [açık sorunlarda](known_issues.md) kayıtlıdır.

## Koleksiyon alanları

Her satır koleksiyona özgü bir alandır. **Koşullu** alanların birlikte kullanımını tablonun altı açıklar. `int / long` hem 32 hem 64 bit tamsayıyı kabul eder. Birden çok tipin listelenmesi dönüştürme yapıldığı anlamına gelmez.

### 1. movies

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| title | string | Evet | En çok 512 karakter |
| original_title | string | Hayır | En çok 512 karakter |
| tmdb_id | int / long | Koşullu | ≥ 1 |
| imdb_id | string | Koşullu | En çok 512 karakter |
| wikidata_id | string | Hayır | En çok 512 karakter |
| overview | string | Hayır | En çok 10000 karakter |
| tagline | string | Hayır | En çok 512 karakter |
| release_date | date | Hayır | — |
| release_year | int | Hayır | 1–9999 |
| runtime_minutes | int / long | Hayır | ≥ 1 |
| original_language | string | Hayır | En çok 3 karakter |
| production_countries | array[string] | Hayır | 1–128 · En çok 2 karakter |
| adult | bool | Hayır | — |
| genres | array[string] | Hayır | 1–64 · En çok 512 karakter |
| company_ids | array[int / long] | Hayır | 1–128 · ≥ 1 |
| collection_id | int / long | Hayır | ≥ 1 |
| poster_path | string | Hayır | En çok 512 karakter |
| backdrop_path | string | Hayır | En çok 512 karakter |
| ratings | object | Hayır | — |
| ratings.tmdb_rating | int / long / double | Hayır | 0–10 |
| ratings.imdb_rating | int / long / double | Hayır | 0–10 |
| ratings.tmdb_vote_count | int / long | Hayır | ≥ 0 |
| ratings.imdb_vote_count | int / long | Hayır | ≥ 0 |
| financials | object | Hayır | — |
| financials.budget | int / long | Hayır | ≥ 0 |
| financials.revenue | int / long | Hayır | ≥ 0 |
| financials.currency | string | Hayır | En çok 3 karakter |

En az bir film kimliği gereklidir. İkisi varsa eşleşme kanıtı uygulamada denetlenir.

### 2. people

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| name | string | Evet | En çok 512 karakter |
| tmdb_id | int / long | Koşullu | ≥ 1, IMDb kimliği yoksa zorunlu |
| imdb_id | string | Koşullu | nm ve en az yedi rakam, TMDb kimliği yoksa zorunlu |
| wikidata_id | string | Hayır | En çok 512 karakter |
| original_name | string | Hayır | En çok 512 karakter |
| biography | string | Hayır | En çok 20000 karakter |
| birthday | date | Hayır | — |
| deathday | date | Hayır | — |
| place_of_birth | string | Hayır | En çok 512 karakter |
| profile_path | string | Hayır | En çok 512 karakter |
| known_for_department | string | Hayır | En çok 512 karakter |

Bu aşamadaki profiller TMDb kaynaklıdır. Kişi IMDb kimliği nm, film IMDb kimliği tt ile başlar.

### 3. movie_credits

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| movie_id | objectId | Evet | movies |
| person_id | objectId | Evet | people |
| relationship_id | string | Evet | En çok 512 karakter |
| credit_id | string | Hayır | En çok 512 karakter |
| credit_type | string | Evet | cast, crew |
| role | string | Evet | cast, crew, director |
| character | string | Hayır | En çok 512 karakter |
| cast_order | int / long | Hayır | ≥ 0 |
| job | string | Koşullu | En çok 512 karakter |
| department | string | Koşullu | En çok 512 karakter |

cast kaydında job ve department olmaz. crew için ikisi de gerekir. Director ve Directing birlikteyse role değeri director olur. Ekip kaydında karakter ve oyuncu sırası bulunmaz.

### 4. books

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| title | string | Evet | En çok 512 karakter |
| wikidata_id | string | Koşullu | En çok 512 karakter |
| open_library_id | string | Koşullu | En çok 512 karakter |
| first_publish_year | int | Hayır | 1–9999 |
| kind | string | Hayır | En çok 512 karakter |
| languages | array[string] | Hayır | 1–128 · En çok 3 karakter |

Eserin en az bir kaynak kimliği gerekir. Open Library eser kimliği W ile biter.

### 5. book_editions

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| book_id | objectId | Evet | books |
| title | string | Evet | En çok 512 karakter |
| open_library_edition_id | string | Evet | En çok 512 karakter |
| isbn13 | array[string] | Hayır | 1–128 · En çok 512 karakter |
| languages | array[string] | Hayır | 1–128 · En çok 3 karakter |
| published_date | string | Hayır | En çok 512 karakter |
| page_count | int / long | Hayır | ≥ 1 |
| publishers | array[string] | Hayır | 1–128 · En çok 512 karakter |

Baskı kimliği M ile biter. Dönüşümden gelen work_id, books belgesinin _id değerine çözülür.

### 6. authors

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| name | string | Evet | En çok 512 karakter |
| wikidata_id | string | Koşullu | En çok 512 karakter |
| open_library_id | string | Koşullu | En çok 512 karakter |
| birth_date | string | Hayır | En çok 512 karakter |
| death_date | string | Hayır | En çok 512 karakter |

En az bir kaynak kimliği gerekir. Open Library yazar kimliği A ile biter.

### 7. book_authorships

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| book_id | objectId | Evet | books |
| author_id | objectId | Evet | authors |

### 8. movie_book_relations

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| movie_id | objectId | Evet | movies |
| book_id | objectId | Evet | books |
| relation_type | string | Evet | based_on |
| verification_status | string | Evet | verified_adaptation |
| verified_at | date | Evet | — |
| film_qid | string | Hayır | En çok 512 karakter |
| evidence | array[string] | Evet | 1–128 · P144, P31, P345, P4947 |

Uyarlamada Wikidata P144 kanıtı gerekir. Kaynak eserin türü 4.7 tarafından ayrıca denetlenir.

### 9. soundtracks

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| title | string | Evet | En çok 512 karakter |
| wikidata_id | string | Koşullu | En çok 512 karakter |
| musicbrainz_release_group_id | string | Koşullu | En çok 512 karakter |

Grup MBID veya Wikidata kimliğinden en az biri gerekir. Tek başına baskı kimliği albüm grubunu doğrulamaz.

### 10. soundtrack_releases

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| soundtrack_id | objectId | Evet | soundtracks |
| musicbrainz_release_id | string | Evet | En çok 512 karakter |
| title | string | Evet | En çok 512 karakter |
| release_date | string | Hayır | En çok 512 karakter |
| artist_ids | array[objectId] | Hayır | artists |

### 11. artists

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| name | string | Evet | En çok 512 karakter |
| musicbrainz_artist_id | string | Evet | En çok 512 karakter |
| wikidata_id | string | Hayır | En çok 512 karakter |

### 12. recordings

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| title | string | Evet | En çok 512 karakter |
| musicbrainz_recording_id | string | Evet | En çok 512 karakter |
| artist_ids | array[objectId] | Hayır | artists |
| duration_ms | int / long | Hayır | ≥ 0 |
| isrcs | array[string] | Hayır | 1–128 · En çok 512 karakter |

### 13. tracks

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| release_id | objectId | Evet | soundtrack_releases |
| recording_id | objectId | Evet | recordings |
| sequence | int / long | Evet | ≥ 1 |
| disc_number | int / long | Hayır | ≥ 1 |
| track_number | int / long | Hayır | ≥ 1 |
| title | string | Hayır | En çok 512 karakter |
| duration_ms | int / long | Hayır | ≥ 0 |
| artist_ids | array[objectId] | Hayır | artists |

### 14. movie_soundtrack_relations

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| movie_id | objectId | Evet | movies |
| relation_type | string | Evet | album, composer, usage |
| evidence | array[string] | Evet | 1–16 · En çok 100 karakter |
| soundtrack_id | objectId | Koşullu | soundtracks |
| recording_id | objectId | Koşullu | recordings |
| person_id | objectId | Koşullu | people |
| artist_id | objectId | Koşullu | artists |
| composer_qid | string | Koşullu | En çok 512 karakter |
| method | string | Koşullu | cue_sheet, film_credits |

Tek hedef seçilir. album için soundtrack_id, usage için recording_id ve yöntem gerekir. composer için person_id, artist_id veya yalnız kaynak referansı olan composer_qid seçilir. Albüm kanıtı P406, besteci kanıtı P86 veya Original Music Composer olmalıdır. Aday bağlantılar aktarılmaz.

### 15. watch_providers

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| provider_id | int / long | Evet | ≥ 1 |
| provider_name | string | Evet | En çok 512 karakter |
| logo_path | string | Hayır | En çok 512 karakter |

### 16. availability_observations

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| movie_id | objectId | Evet | movies |
| region | string | Evet | En çok 2 karakter |
| observed_at | date | Evet | — |
| last_verified_at | date | Koşullu | — |
| current | bool | Evet | — |
| review | bool | Evet | — |
| status | string | Evet | available, no_offers_found, unsupported_region, region_not_listed, missing_provider_data, invalid_provider_data, conflicting_availability, stale_observation, api_error, api_access_restricted, unknown |

Güncel gözlemin durumu available veya no_offers_found olmalı ve doğrulama zamanı bulunmalıdır. Eksik yanıt veya hata son başarılı gözlemi silmez.

### 17. movie_availability

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| observation_id | objectId | Evet | availability_observations |
| watch_provider_id | objectId | Evet | watch_providers |
| access_type | string | Evet | flatrate, rent, buy, free, ads |
| display_priority | int / long | Hayır | ≥ 0 |

Dönüşümün observation_id metni ve provider_id sayısı ilgili belgelerin ObjectId değerlerine çözülür. Teklif yalnızca uygun gözleme bağlanır.

### 18. etl_logs

| Alan | BSON tipi | Zorunlu | Hedef veya sınır |
|---|---|---|---|
| _id | objectId | Evet | — |
| run_id | string | Evet | En çok 512 karakter |
| stage | string | Evet | validation |
| observed_at | date | Evet | — |
| state | string | Evet | ready, partial, review, blocked |
| ready | bool | Evet | — |
| checked | int / long | Evet | ≥ 0 |
| clean | int / long | Evet | ≥ 0 |
| review | int / long | Evet | ≥ 0 |
| rejected | int / long | Evet | ≥ 0 |
| missing_sections | array[string] | Hayır | 1–4 · people, books, music, platforms |
| severity | object | Hayır | — |
| severity.critical | int / long | Hayır | ≥ 0 |
| severity.error | int / long | Hayır | ≥ 0 |
| severity.warning | int / long | Hayır | ≥ 0 |

ready bayrağı yalnız ready durumunda doğru olur. Bu durumda en az bir temiz kayıt kontrol edilmiş olmalı, önem sayaçları pozitif olmamalı, inceleme ve ret sayaçları sıfır olmalı ve eksik bölüm listesi bulunmamalıdır.

## Uygulamada kontrol edilecek kurallar

Belge kuralı ObjectId tipini sınar. Hedef koleksiyonda kayıt bulunduğu, film ile kişi ilişkisinin doğruluğu, aynı kaydın tekrar etmeyişi, ülke kodunun desteklenmesi ve yalnız bir bölge gözleminin güncel olması ayrı kontrollerdir. ISBN sağlama basamağı, UTC dönüşümü, tarih sırası, kaynağın güvenilirliği, kanıtın gerçekliği, toplam sayaç tutarlılığı ve izin verilen saklama süresi de yalnızca tip kontrolüyle belirlenemez.

Örneğin teklifsiz bir TR gözlemine teklif bağlanması, tek başına geçerli iki belge üretse bile ilişkisel hatadır. [4.10 denetimleri](validation.md) dönüşümde benzer ilişkileri inceler. Son gerçek örneğin durumu hâlâ `partial`. Şema tasarımı yükleme izni vermez.

## Sınırlar

Bu aşamada yalnızca doğrulayıcı tanımları ve [çevrimdışı testler](../tests/test_mongodb_schema.py) hazırlandı. Koleksiyon oluşturulmadı, doğrulayıcı kurulmadı, bağlantı açılmadı ve indeks veya yükleme kodu eklenmedi. Testler BSON dönüşümünü ve kullanılan kural alt kümesini yerelde sınar. MongoDB sunucusunun doğrulayıcıyı çalıştırdığı ayrıca doğrulanmadı.

## Test kanıtı

79 odaklı test geçti. Tam paket ve ağ engelli tekrarda ayrı ayrı 1.462 geçti, 0 başarısız, 7 atlandı. Altı canlı API testi ve bir yerel IMDb entegrasyon testi kapalıydı. compileall, pip check ve git diff --check başarılı. Ortam dosyalarındaki 94 değişken adı eşleşti.
