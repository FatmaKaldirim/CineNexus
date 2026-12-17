# CineNexus – Veri Eşleştirme ve Dönüştürme Dokümantasyonu

## 1. Amaç ve Kapsam

Bu belge, CineNexus projesinde farklı veri kaynaklarından elde edilen
ham verilerin hedef veri modeline dönüştürülmesi, temizlenmesi,
doğrulanması, eşleştirilmesi ve birleştirilmesi için kullanılacak
kuralları tanımlar.

Belge aşağıdaki süreçleri kapsamaktadır:

- Kaynak ve hedef veri alanlarının eşleştirilmesi
- Veri tipi dönüşümleri
- Veri normalizasyonu
- Kaynaklar arası kayıt eşleştirme
- Veri birleştirme
- Kaynak önceliklerinin belirlenmesi
- Eksik ve hatalı verilerin yönetilmesi
- Tekrar eden kayıtların önlenmesi
- Hesaplanan veri alanlarının oluşturulması
- Veri kalitesi kontrolleri
- MongoDB veri yükleme kuralları
- Veri güncelleme stratejileri
- ETL hata yönetimi
- Veri güvenliği ve lisans kontrolleri

Hedef veri alanları data_dictionary.md belgesine,
veri kaynakları ise data_sources.md belgesine dayanmaktadır.

## 2. Genel ETL Akışı

    Veri Kaynakları
          |
          v
       Extract
          |
          v
       Ham Veri
          |
          v
      Transform
          |
          +-- Veri temizleme
          +-- Veri normalizasyonu
          +-- Veri doğrulama
          +-- Kayıt eşleştirme
          +-- Veri birleştirme
          +-- Hesaplanan alanlar
          |
          v
         Load
          |
          v
        MongoDB
          |
          v
        FastAPI
          |
          v
      React Frontend

Kalıcı depolama ve ham veri saklama işlemleri yalnızca ilgili
veri kaynağının kullanım koşulları izin verdiğinde yapılacaktır.

Spotify gibi canlı veri entegrasyonu gerektiren kaynaklar
ayrı bir erişim mekanizması üzerinden yönetilecektir.

## 3. Genel Alan İsimlendirme Kuralları

Hedef veri modelinde snake_case isimlendirme standardı
kullanılacaktır.

| Kaynak Alanı | Hedef Alan |
|---|---|
| averageRating | imdb_rating |
| numVotes | imdb_vote_count |
| publishedDate | published_date |
| pageCount | page_count |
| first_publish_year | first_publish_year |
| external_urls.spotify | spotify_url |
| vote_average | tmdb_rating |
| vote_count | tmdb_vote_count |

Harici kaynak kimlikleri, MongoDB'nin dahili ObjectId
kimliklerinden ayrı saklanacaktır.

Örneğin:

- _id: MongoDB belge kimliği
- tmdb_id: TMDb kaynak kimliği
- imdb_id: IMDb kaynak kimliği
- wikidata_id: Wikidata kaynak kimliği

## 4. TMDb Film Verileri Eşleştirmesi

Kaynak endpoint:

GET /movie/{movie_id}

Hedef veri grubu: movies

| Kaynak Alanı | Hedef Alan | Dönüşüm |
|---|---|---|
| id | tmdb_id | Integer |
| imdb_id | imdb_id | String |
| title | title | Metin temizleme |
| original_title | original_title | Metin temizleme |
| overview | overview | Boş değer kontrolü |
| tagline | tagline | Boş değer kontrolü |
| release_date | release_date | Tarih doğrulama |
| release_date | release_year | Yıl bilgisini çıkar |
| runtime | runtime | Integer |
| original_language | original_language | Dil kodu |
| spoken_languages | spoken_languages | Dil kodlarını çıkar |
| origin_country | origin_countries | Ülke kodları listesi |
| production_countries | production_countries | ISO ülke kodlarını çıkar |
| genres[].id | genre_ids | Integer listesi |
| production_companies[].id | company_ids | Integer listesi |
| belongs_to_collection.id | collection_id | Null kontrolü |
| poster_path | poster_path | String |
| backdrop_path | backdrop_path | String |
| homepage | homepage | URL doğrulama |
| status | status | String |
| popularity | popularity | Double |
| adult | adult | Boolean |
| budget | budget | Long, sıfır kontrolü |
| revenue | revenue | Long, sıfır kontrolü |
| vote_average | tmdb_rating | Double |
| vote_count | tmdb_vote_count | Integer |

Sistem tarafından oluşturulacak alanlar:

- created_at
- updated_at
- source
- fetched_at

source ve fetched_at bilgileri gerektiğinde data_provenance
veri grubunda tutulacaktır.

### 4.1. Film Veri Dönüşüm Örneği

Ham TMDb verisi:

```json
{
    "id": 157336,
    "imdb_id": "tt0816692",
    "title": "Interstellar",
    "release_date": "2014-11-04",
    "runtime": 169,
    "budget": 165000000,
    "revenue": 746606706,
    "vote_average": 8.494,
    "vote_count": 42155,
    "genres": [
        {"id": 12, "name": "Adventure"},
        {"id": 18, "name": "Drama"},
        {"id": 878, "name": "Science Fiction"}
    ]
}
```

Dönüştürülmüş mantıksal film verisi:

```json
{
    "tmdb_id": 157336,
    "imdb_id": "tt0816692",
    "title": "Interstellar",
    "release_date": "2014-11-04",
    "release_year": 2014,
    "runtime": 169,
    "genre_ids": [12, 18, 878],
    "budget": 165000000,
    "revenue": 746606706,
    "currency": "USD",
    "tmdb_rating": 8.494,
    "tmdb_vote_count": 42155
}
```

Bu örnek gerçek API testinden alınan değerlere dayanmaktadır.
Fiziksel MongoDB belge yapısı veritabanı tasarımında belirlenecektir.

## 5. IMDb Veri Setleri Eşleştirmesi

### 5.1. title.basics.tsv.gz

| Kaynak Alanı | Hedef Alan | Dönüşüm |
|---|---|---|
| tconst | imdb_id | String |
| titleType | title_type | String |
| primaryTitle | title | Metin temizleme |
| originalTitle | original_title | Metin temizleme |
| isAdult | adult | 0/1 değerini Boolean yap |
| startYear | release_year | Integer |
| endYear | end_year | Integer veya null |
| runtimeMinutes | runtime | Integer |
| genres | genres | Virgülle ayrılmış liste |

İlk aşamada titleType değeri movie olan kayıtlar
öncelikli olarak işlenecektir.

title_type ve end_year, ham veri işleme alanlarıdır.
Hedef film modeline eklenmeleri gerekirse veri sözlüğü güncellenecektir.

### 5.2. title.ratings.tsv.gz

| Kaynak Alanı | Hedef Alan | Dönüşüm |
|---|---|---|
| tconst | imdb_id | String |
| averageRating | imdb_rating | Double |
| numVotes | imdb_vote_count | Integer |

### 5.3. title.crew.tsv.gz

| Kaynak Alanı | Hedef Alan | Dönüşüm |
|---|---|---|
| tconst | imdb_id | String |
| directors | director_imdb_ids | Liste |
| writers | writer_imdb_ids | Liste |

Yönetmen ve senarist kimlikleri movie_credits ilişkilerine
dönüştürülecektir.

### 5.4. title.principals.tsv.gz

| Kaynak Alanı | Hedef Alan | Dönüşüm |
|---|---|---|
| tconst | imdb_id | String |
| nconst | person_imdb_id | String |
| ordering | cast_order | Integer |
| category | credit_type / job | Rol eşleştirmesi |
| job | job | String |
| characters | character | JSON liste ayrıştırma |

Birden fazla karakter bulunması durumunda karakterler
ayrı ilişkilere veya uygun bir liste yapısına dönüştürülecektir.

### 5.5. name.basics.tsv.gz

| Kaynak Alanı | Hedef Alan | Dönüşüm |
|---|---|---|
| nconst | imdb_id | String |
| primaryName | name | Metin temizleme |
| birthYear | birth_year | Integer |
| deathYear | death_year | Integer |
| primaryProfession | professions | Liste |
| knownForTitles | known_for_imdb_ids | Liste |

Yalnızca doğum yılı biliniyorsa yapay bir doğum tarihi
oluşturulmayacaktır.

birth_year ve death_year gibi kısmi tarih alanları gerektiğinde
kişi modeline eklenecektir.

### 5.6. IMDb Eksik Veri Kuralları

IMDb veri setlerinde eksik değerleri temsil eden \N
ifadeleri null olarak değerlendirilecektir.

- Sayısal alanlardaki boş değerler null yapılacaktır.
- Geçersiz yıllar doğrulama sürecine alınacaktır.
- Kimliği bulunmayan kayıtlar otomatik eşleştirilmeyecektir.
- Film türleri virgülle ayrılarak listeye dönüştürülecektir.
- Ham TSV dosyaları GitHub'a yüklenmeyecektir.
- Veri işleme işlemleri bellek kullanımına göre parçalı
  olarak gerçekleştirilebilecektir.

## 6. TMDb ve IMDb Film Eşleştirmesi

Birincil eşleştirme anahtarı:

    TMDb.imdb_id = IMDb.tconst

Örnek:

    TMDb ID: 157336
    TMDb imdb_id: tt0816692
    IMDb tconst: tt0816692

Aynı IMDb kimliğine sahip kayıtlar aynı filme ait kabul
edilecektir. Çelişkili kimlik bulunması durumunda kayıt
manuel doğrulama sürecine alınacaktır.

Birleştirme sırasında:

- Film detayları TMDb üzerinden alınacaktır.
- IMDb puanı IMDb veri setinden alınacaktır.
- TMDb puanı TMDb üzerinden alınacaktır.
- Puanlar birbirinin üzerine yazılmayacaktır.
- Eksik film detayları izinli alternatif kaynaklarla
  tamamlanabilecektir.

IMDb kimliği bulunmadığında film adı, orijinal adı,
yayın yılı, yönetmen ve süre gibi bilgiler kullanılarak
eşleştirme adayları oluşturulabilecektir.

Yalnızca isim benzerliğine dayanarak otomatik kesin
eşleştirme yapılmayacaktır.

## 7. Oyuncu ve Yönetmen Verileri Eşleştirmesi

Kaynak endpoint:

GET /person/{person_id}

Hedef veri grubu: people

| Kaynak Alanı | Hedef Alan |
|---|---|
| id | tmdb_id |
| imdb_id | imdb_id |
| name | name |
| original_name | original_name |
| also_known_as | also_known_as |
| biography | biography |
| birthday | birthday |
| deathday | deathday |
| place_of_birth | place_of_birth |
| gender | gender |
| known_for_department | known_for_department |
| popularity | popularity |
| profile_path | profile_path |
| homepage | homepage |

### 7.1. Kişi Eşleştirme Anahtarları

Öncelik sırası:

1. TMDb kişi kimliği
2. IMDb kişi kimliği
3. Wikidata kişi kimliği
4. Destekleyici isim ve biyografik bilgiler

Farklı kaynak kimlikleri arasında çelişki bulunursa
otomatik birleştirme yapılmayacaktır.

Oyuncu, yönetmen, senarist ve besteci gibi roller
aynı kişi kaydına bağlanacaktır.

Aynı kişi farklı görevler üstlendiğinde yeni kişi kaydı
oluşturmak yerine yeni film-kişi ilişkisi oluşturulacaktır.

## 8. Film ve Kişi İlişkileri

Kaynak endpoint:

GET /movie/{movie_id}/credits

Hedef veri grubu: movie_credits

### 8.1. Oyuncular

| Kaynak Alanı | Hedef Alan |
|---|---|
| cast[].id | person_id üzerinden kişi eşleştirme |
| cast[].credit_id | credit_id |
| cast[].character | character |
| cast[].order | cast_order |
| Sabit değer: cast | credit_type |

### 8.2. Film Ekibi

| Kaynak Alanı | Hedef Alan |
|---|---|
| crew[].id | person_id üzerinden kişi eşleştirme |
| crew[].credit_id | credit_id |
| crew[].department | department |
| crew[].job | job |
| Sabit değer: crew | credit_type |

TMDb kişi kimliği önce people veri grubunda aranacak,
ardından dahili ObjectId ilişki alanına aktarılacaktır.

Filmde görev alan kişiler görevlerine göre sınıflandırılacaktır.

Örnek:

- Director: Yönetmen
- Producer: Yapımcı
- Screenplay: Senarist
- Writer: Yazar
- Original Music Composer: Film müziği bestecisi
- Director of Photography: Görüntü yönetmeni
- Editor: Kurgu yönetmeni

## 9. Film Türleri ve Anahtar Kelimeler

### 9.1. Film Türleri

Kaynak:

GET /genre/movie/list

| Kaynak Alanı | Hedef Alan |
|---|---|
| genres[].id | tmdb_id |
| genres[].name | name |

IMDb tür adları TMDb türleriyle kontrollü bir eşleştirme
tablosu üzerinden ilişkilendirilecektir.

Örneğin:

| IMDb Türü | TMDb Türü |
|---|---|
| Sci-Fi | Science Fiction |
| Action | Action |
| Drama | Drama |
| Comedy | Comedy |
| Romance | Romance |

Karşılığı bulunmayan türler zorla eşleştirilmeyecektir.

### 9.2. Anahtar Kelimeler

Kaynak:

GET /movie/{movie_id}/keywords

| Kaynak Alanı | Hedef Alan |
|---|---|
| keywords[].id | tmdb_id |
| keywords[].name | name |

Anahtar kelimeler film kayıtlarında keyword_ids
alanı üzerinden ilişkilendirilecektir.

## 10. Yapım Şirketleri ve Film Serileri

### 10.1. Yapım Şirketleri

Hedef veri grubu: companies

| Kaynak Alanı | Hedef Alan |
|---|---|
| id | tmdb_id |
| name | name |
| logo_path | logo_path |
| origin_country | origin_country |
| description | description |
| headquarters | headquarters |
| homepage | homepage |
| parent_company.id | parent_company_id |

### 10.2. Film Serileri

Hedef veri grubu: movie_collections

| Kaynak Alanı | Hedef Alan |
|---|---|
| id | tmdb_id |
| name | name |
| overview | overview |
| poster_path | poster_path |
| backdrop_path | backdrop_path |
| parts[].id | movie_ids |

movie_ids alanına aktarılacak kimlik türü fiziksel
veritabanı tasarımında kesinleştirilecektir.

TMDb koleksiyonları ile Marvel gibi geniş sinema
evrenleri aynı kavram olarak değerlendirilmemelidir.

Sinema evrenleri özel koleksiyonlar veya film
maratonları üzerinden tanımlanabilecektir.

## 11. Film Videoları ve Fragmanlar

Kaynak:

GET /movie/{movie_id}/videos

Hedef veri grubu: movie_videos

| Kaynak Alanı | Hedef Alan |
|---|---|
| results[].id | external_video_id |
| results[].name | name |
| results[].key | key |
| results[].site | site |
| results[].type | type |
| results[].official | official |
| results[].iso_639_1 | language |
| results[].published_at | published_at |

YouTube video bağlantısı gerektiğinde şu biçimde oluşturulabilir:

    https://www.youtube.com/watch?v={key}

Resmi fragmanlar öncelikli olarak gösterilecektir.

Videolar izinsiz indirilmeyecek veya yeniden
barındırılmayacaktır.

## 12. Finansal Veri Dönüşümleri

Ana kaynak: TMDb
Tamamlayıcı kaynak: Wikidata

| Kaynak Alanı | Hedef Alan |
|---|---|
| TMDb.budget | budget |
| TMDb.revenue | revenue |
| Wikidata.P2130 | budget |
| Wikidata.P2142 | revenue |
| Kaynak para birimi | currency |

### 12.1. Eksik Finansal Veriler

TMDb bütçe veya gişe değeri 0 olarak döndüğünde,
değerin gerçekten sıfır olduğu doğrulanamıyorsa
bilinmeyen veri olarak değerlendirilecektir.

Örnek:

    budget = 0 -> budget = null

### 12.2. Hesaplanan Alanlar

    gross_difference = revenue - budget

    revenue_budget_ratio = revenue / budget

    gross_return_percentage =
        ((revenue - budget) / budget) * 100

Hesaplama koşulları:

- Bütçe ve gişe verisi bulunmalıdır.
- İki tutarın para birimleri uyumlu olmalıdır.
- Bölme işlemlerinde bütçe sıfırdan büyük olmalıdır.
- Finansal verilerin kapsamı karşılaştırılabilir olmalıdır.
- Eksik verilerle yanıltıcı hesaplama yapılmamalıdır.

### 12.3. Interstellar Örneği

    budget = 165000000 USD
    revenue = 746606706 USD

    gross_difference = 581606706 USD
    revenue_budget_ratio ≈ 4.52
    gross_return_percentage ≈ 352.49%

Bu değerler gerçek net kâr veya gerçek yatırım
getirisi olarak sunulmayacaktır.

## 13. Open Library Veri Eşleştirmesi

Kaynak:

GET /search.json

Hedef veri grubu: books

| Kaynak Alanı | Hedef Alan | Dönüşüm |
|---|---|---|
| docs[].key | open_library_id | /works/ ön ekini kaldır |
| docs[].title | title | Metin temizleme |
| docs[].author_name | author_names | Liste |
| docs[].author_key | author_ids | Yazar kayıtlarıyla eşleştir |
| docs[].first_publish_year | first_publish_year | Integer |
| docs[].edition_count | edition_count | Integer |
| docs[].cover_i | cover_id | Integer |
| docs[].language | languages | Dil kodlarını normalleştir |
| docs[].series_name | series_name | Çoklu değer kontrolü |
| docs[].series_position | series_position | Uygunsa Integer |
| docs[].subject | subjects | Liste |

### 13.1. Open Library Kimlik Normalizasyonu

Ham değer:

    /works/OL893414W

Normalleştirilmiş değer:

    OL893414W

Kapak bağlantısı:

    https://covers.openlibrary.org/b/id/{cover_id}-L.jpg

Eser bağlantısı:

    https://openlibrary.org/works/{open_library_id}

Yazar bağlantısı:

    https://openlibrary.org/authors/{author_id}

Kapak veya yazar bağlantısı oluşturulmadan önce
ilgili kimliğin geçerli olduğu kontrol edilecektir.

Bir eser birden fazla seriye aitse bilgiler kaybedilmeyecek,
gerekirse seri alanları liste yapısına dönüştürülecektir.

## 14. Google Books Veri Eşleştirmesi

Kaynak:

GET /volumes

Hedef veri grubu: book_editions

| Kaynak Alanı | Hedef Alan | Dönüşüm |
|---|---|---|
| items[].id | google_books_id | String |
| volumeInfo.title | title | Metin temizleme |
| volumeInfo.authors | author_names | Liste |
| volumeInfo.publisher | publisher | String |
| volumeInfo.publishedDate | published_date | Tarih hassasiyetini koru |
| volumeInfo.description | description | Metin ve güvenlik kontrolü |
| volumeInfo.pageCount | page_count | Integer, sıfır kontrolü |
| volumeInfo.categories | categories | Liste |
| volumeInfo.language | language | Dil kodu |
| volumeInfo.imageLinks.thumbnail | thumbnail_url | URL |
| volumeInfo.previewLink | preview_url | URL |
| volumeInfo.infoLink | info_url | URL |
| saleInfo.saleability | saleability | String |
| accessInfo.country | access_country | Ülke kodu |
| accessInfo.viewability | viewability | String |

industryIdentifiers listesinden ISBN_10 ve ISBN_13
alanları ayrı ayrı çıkarılacaktır.

### 14.1. ISBN Dönüşümü

Kaynak veri:

```json
[
    {
        "type": "ISBN_13",
        "identifier": "9780143111580"
    },
    {
        "type": "ISBN_10",
        "identifier": "0143111582"
    }
]
```

Hedef veri:

```json
{
    "isbn_13": "9780143111580",
    "isbn_10": "0143111582"
}
```

ISBN değerleri sayısal veri tipinde saklanmayacaktır.

ISBN içindeki tire ve boşluklar kaldırılacak,
uzunluk ve kontrol basamağı doğrulanacaktır.

### 14.2. Sayfa Sayısı Dönüşümü

    pageCount = 0 -> page_count = null

Sıfır olarak gelen bilinmeyen sayfa sayıları
gerçek kitap uzunluğu olarak kullanılmayacaktır.

### 14.3. Yayın Tarihi Dönüşümü

| Kaynak Değer | published_date | date_precision |
|---|---|---|
| 2016 | 2016 | year |
| 2016-10 | 2016-10 | month |
| 2016-10-25 | 2016-10-25 | day |

Eksik ay veya gün bilgileri yapay olarak
tamamlanmayacaktır.

## 15. Open Library ve Google Books Eşleştirmesi

Kitaplar iki farklı seviyede değerlendirilecektir:

1. Eser (Work)
2. Baskı (Edition)

Bir eserin farklı dillerde ve yayınevlerinde çok sayıda
baskısı bulunabilir.

### 15.1. Dune Örneği

Open Library eser bilgileri:

    open_library_id = OL893414W
    title = Dune
    first_publish_year = 1965
    author = Frank Herbert

Google Books baskı bilgileri:

    google_books_id = daWMEAAAQBAJ
    published_date = 2016-10-25
    isbn_13 = 9780143111580

1965 kitabın ilk yayın yılıdır.
2016 ilgili Google Books baskısının yayın yılıdır.

Bu iki değer farklı alanlarda saklanacaktır.

### 15.2. Eşleştirme Öncelikleri

1. Doğrulanmış harici kaynak kimlikleri
2. Aynı baskıya ait ISBN
3. Kitap adı ve yazar
4. İlk yayın yılı ve destekleyici bilgiler
5. Manuel doğrulama

ISBN eşleşmesi öncelikle kitap baskısını tanımlar.

Kitap adı ve yazar eşleşmesi, eser ilişkisi için
aday oluşturabilir ancak tek başına kesin eşleşme değildir.

## 16. Wikidata Veri Eşleştirmesi

| Wikidata Property | Hedef Veri |
|---|---|
| P345 | imdb_id |
| P4947 | tmdb_id |
| P144 | Film ve kaynak eser ilişkisi |
| P57 | Yönetmen ilişkisi |
| P161 | Oyuncu ilişkisi |
| P86 | Besteci ilişkisi |
| P58 | Senarist ilişkisi |
| P50 | Yazar ilişkisi |
| P577 | Yayın tarihi |
| P136 | Tür ilişkisi |
| P2130 | Yapım maliyeti |
| P2142 | Gişe geliri |
| P166 | Ödül |
| P1411 | Ödül adaylığı |
| P212 | ISBN-13 |
| P957 | ISBN-10 |
| P648 | Open Library kimliği |
| P675 | Google Books kimliği |

SPARQL yanıtında bulunan results.bindings dizisi
işlenerek ilgili value alanları çıkarılacaktır.

### 16.1. Wikidata Kimlik Dönüşümü

Ham değer:

    http://www.wikidata.org/entity/Q60834962

Hedef değer:

    Q60834962

Wikidata etiketinin bulunamadığı durumlarda kimlik
bilgisi korunacaktır.

Etiket olarak yalnızca Q kimliği döndüğünde bu değer
gerçek film veya kitap adı olarak kullanılmayacaktır.

Öncelikle diğer güvenilir kaynaklardaki isim bilgileri
ve alternatif dil etiketleri değerlendirilecektir.

### 16.2. Film-Kitap İlişkisi

Test edilen ilişki:

    IMDb Film ID: tt1160419
    Wikidata Film ID: Q60834962
    Wikidata Kitap ID: Q190192
    Kitap adı: Dune

Eşleştirme akışı:

    TMDb imdb_id
          |
          v
    Wikidata P345
          |
          v
    Film Wikidata Kimliği
          |
          v
    Wikidata P144
          |
          v
    Kaynak Eser
          |
          v
    Open Library / Google Books

P144 ilişkisi film-kitap bağlantısı için kaynak
kanıtlarından biri olarak kullanılacaktır.

İlgili eserin gerçekten kitap veya edebi eser
olduğu ayrıca kontrol edilecektir.

## 17. Spotify Canlı Veri Eşleştirmesi

Spotify verileri varsayılan olarak canlı API yanıtı
üzerinden kullanılacaktır.

Kalıcı depolama izni ayrıca doğrulanmadan bu veriler
MongoDB'ye toplu şekilde aktarılmayacaktır.

### 17.1. Albüm Verileri

| Kaynak Alanı | Canlı Hedef Alan |
|---|---|
| albums.items[].id | spotify_album_id |
| albums.items[].name | album_name |
| albums.items[].artists | artists |
| albums.items[].images | image_url |
| albums.items[].release_date | release_date |
| albums.items[].total_tracks | total_tracks |
| albums.items[].external_urls.spotify | spotify_album_url |

### 17.2. Parça Verileri

| Kaynak Alanı | Canlı Hedef Alan |
|---|---|
| items[].id | spotify_track_id |
| items[].name | track_name |
| items[].artists | artists |
| items[].duration_ms | duration_ms |
| items[].track_number | track_number |
| items[].disc_number | disc_number |
| items[].external_urls.spotify | spotify_track_url |
| items[].is_playable | is_playable |

### 17.3. Film ve Albüm Eşleştirmesi

Aşağıdaki kriterler değerlendirilecektir:

- Film adı
- Filmin orijinal adı
- Film müziği bestecisi
- Albüm adı
- Albüm türü
- Albüm yayın tarihi
- Doğrulanmış harici kimlikler

Orijinal soundtrack, canlı performans, cover,
remix ve alternatif kayıtlar birbirinden ayrılacaktır.

### 17.4. Spotify Test Örneği

    Film: Interstellar
    Besteci: Hans Zimmer
    Album ID: 3B61kSKTxlY36cYgzvf3cP
    Toplam parça: 30

Parça örneği:

    Track: Cornfield Chase
    Track ID: 6pWgRkpqVfxnj3WuIcJ7WP

Spotify bağlantısı API yanıtından alınacaktır.

### 17.5. Sayfalama

API yanıtında next alanı kontrol edilecektir.

- next = null: Son sayfa
- next dolu: Sonraki sayfa mevcut

Albümdeki tüm parçaları getirmek için gerektiğinde
sayfalama uygulanacaktır.

## 18. MusicBrainz Veri Eşleştirmesi

MusicBrainz API testi henüz başarıyla tamamlanmamıştır.

Aşağıdaki eşleştirmeler planlanan veri modelidir.
Gerçek API yanıtları alındıktan sonra doğrulanacaktır.

### 18.1. Albüm Verileri

| Kaynak Alanı | Hedef Alan |
|---|---|
| Release.id | musicbrainz_release_id |
| ReleaseGroup.id | musicbrainz_release_group_id |
| title | title |
| artist-credit | artist_names |
| date | release_date |
| primary-type | album_type |

### 18.2. Müzik Kayıtları

| Kaynak Alanı | Hedef Alan |
|---|---|
| recording.id | musicbrainz_recording_id |
| title | title |
| length | duration_ms |
| artist-credit | artist_names |
| track.position | track_number |
| medium.position | disc_number |
| isrcs | isrc |

Release Group, Release ve Recording kayıtları
birbirinden farklı varlıklar olarak değerlendirilecektir.

Aynı müzik kaydı birden fazla albümde bulunabilir.

MusicBrainz ve Spotify kayıtları uygun kimlikler,
parça adı, sanatçı, albüm ve süre bilgileri üzerinden
doğrulanabilecektir.

## 19. Dijital Yayın Platformları Eşleştirmesi

Kaynak:

GET /movie/{movie_id}/watch/providers

Hedef veri grupları:

- watch_providers
- movie_availability

### 19.1. Platform Bilgileri

| Kaynak Alanı | Hedef Alan |
|---|---|
| provider_id | provider_id |
| provider_name | provider_name |
| logo_path | logo_path |

### 19.2. Film Yayın Bilgileri

| Kaynak Alanı | Hedef Alan |
|---|---|
| Film kimliği | movie_id |
| results ülke anahtarı | region |
| flatrate / rent / buy / free / ads | access_type |
| provider_id | provider_id |
| display_priority | display_priority |
| results.{region}.link | watch_url |

Varsayılan ülke TR olacaktır.

Örnek erişim türü dönüşümü:

| Kaynak | Arayüzde Gösterilecek Değer |
|---|---|
| flatrate | Abonelik |
| rent | Kiralama |
| buy | Satın alma |
| free | Ücretsiz |
| ads | Reklam destekli |

Aynı platform farklı erişim türleriyle bulunabilir.

Benzersiz ilişki anahtarı:

    movie_id + provider_id + region + access_type

### 19.3. Güncelleme Kuralları

Yeni ve başarılı bir bölgesel veri sorgusu sonucunda
eski yayın seçenekleri güncellenecektir.

Başarısız API isteği nedeniyle mevcut kayıtlar
silinmeyecektir.

Ülke bilgisinin bulunmaması durumunda filmin ilgili
ülkede hiçbir platformda bulunmadığı kesin olarak
iddia edilmeyecektir.

## 20. Ödül ve Adaylık Verileri

Ana kaynak: Wikidata

| Kaynak Alanı | Hedef Alan |
|---|---|
| Ödül varlık kimliği | wikidata_id |
| Ödül etiketi | name |
| P166 | won |
| P1411 | nominated |
| Ödül yılı bilgisi | year |
| Ödül kategorisi | category |
| İlgili film | movie_id |
| İlgili kişi | person_id |

Ödül yılı ve kategorisi gibi bilgiler mümkün olduğunda
Wikidata statement ve qualifier yapılarından alınacaktır.

Ödül kazanılması ile ödüle aday gösterilmesi
farklı sonuç türleri olarak saklanacaktır.

Eksik ödül verileri sıfır ödül anlamına gelmez.

## 21. Kaynak Öncelikleri

| Veri Alanı | Öncelikli Kaynak | Alternatif Kaynak |
|---|---|---|
| Film adı | TMDb | IMDb |
| Orijinal film adı | TMDb | IMDb |
| Film açıklaması | TMDb | İzinli kaynak |
| Film süresi | TMDb | IMDb |
| IMDb puanı | IMDb | Yok |
| TMDb puanı | TMDb | Yok |
| Bütçe | TMDb | Wikidata |
| Gişe | TMDb | Wikidata |
| Oyuncular | TMDb | IMDb / Wikidata |
| Yönetmen | TMDb | IMDb / Wikidata |
| Besteci | TMDb | Wikidata |
| Film türleri | TMDb | IMDb |
| Film-kitap ilişkisi | Wikidata | Manuel doğrulama |
| Kitap ilk yayın yılı | Open Library | Wikidata |
| Kitap açıklaması | Google Books | Open Library |
| ISBN | Google Books | Open Library |
| Kitap kapağı | Open Library | Google Books |
| Müzik meta verileri | MusicBrainz | İzinli kaynak |
| Spotify bağlantıları | Spotify | Yok |
| Dijital yayın platformları | TMDb / JustWatch | Yok |
| Ödüller | Wikidata | Doğrulanmış kaynak |

Kaynak öncelikleri başlangıç tasarım kararlarıdır.

Veri kalitesi, lisans ve performans değerlendirmeleri
sonucunda değiştirilebilecektir.

## 22. Veri Birleştirme Kuralları

Birden fazla kaynaktan gelen veriler birleştirilirken
aşağıdaki kurallar uygulanacaktır:

1. Benzersiz kaynak kimliklerini kontrol et.
2. Kaynak önceliğini belirle.
3. Veri tipi ve biçimini doğrula.
4. Eksik alanları izinli alternatif kaynaklarla tamamla.
5. Çelişkili değerleri kalite kayıtlarına ekle.
6. Veri kökeni bilgisini koru.
7. Doğrulanmış kaydı hedef veri modeline aktar.

Geçerli bir alan, başka bir kaynaktan gelen null değer
nedeniyle silinmeyecektir.

Bir kaynaktaki veri, farklı anlam taşıyan başka bir
kaynak alanının üzerine yazılmayacaktır.

Örneğin IMDb puanı ile TMDb puanı veya kitabın ilk
yayın yılı ile baskı tarihi birbirine karıştırılmayacaktır.

## 23. Kayıt Eşleştirme Güven Seviyeleri

| Seviye | Açıklama |
|---|---|
| exact | Doğrulanmış ortak kimlik eşleşmesi |
| high | Birden fazla güçlü destekleyici alan |
| medium | Kısmi eşleşme |
| low | Zayıf benzerlik |
| rejected | Geçersiz veya çelişkili eşleşme |

Kimlik dışındaki benzerlikler eşleştirme adayı
oluşturmak için kullanılacaktır.

Önerilen başlangıç güven skoru aralıkları:

| Skor | Değerlendirme |
|---|---|
| 0.90–1.00 | Yüksek güvenli aday |
| 0.70–0.89 | İncelenecek aday |
| 0.00–0.69 | Yetersiz güven |

Bu eşikler henüz deneysel olarak doğrulanmamıştır.

Yüksek skor tek başına kesin eşleşme kanıtı değildir.

Eşikler, doğrulanmış örnek kayıtlar üzerinde yapılacak
eşleştirme testleri sonrasında belirlenecektir.

## 24. Veri Temizleme Kuralları

| Ham Değer | Hedef Değer veya İşlem |
|---|---|
| \N | null |
| NaN | null |
| Geçersiz tarih | null ve kalite kaydı |
| Boş isim | Doğrulama hatası |
| Gereksiz metin boşlukları | strip işlemi |
| Bilinmeyen sıfır bütçe | null |
| Bilinmeyen sıfır gişe | null |
| Bilinmeyen sıfır sayfa sayısı | null |
| Geçersiz ISBN | Kalite kaydı |
| Tekrar eden kaynak kimliği | Birleştirme veya inceleme |
| Negatif süre | Doğrulama hatası |
| Negatif oy sayısı | Doğrulama hatası |
| Bilinmeyen dil kodu | Ham değeri koru ve işaretle |
| Yinelenen liste elemanları | Kontrollü tekrar temizleme |

Tüm metinler UTF-8 ile uyumlu şekilde işlenecektir.

Türkçe ve diğer dillere ait özel karakterler
korunacaktır.

Arama ve eşleştirme için oluşturulan normalize
metinler orijinal görüntüleme metninin yerine
kullanılmayacaktır.

## 25. Null, Boş Liste ve Sıfır Ayrımı

Aşağıdaki değerler aynı anlama gelmemektedir:

    null
    []
    0
    false
    ""

null:

Verinin bilinmediği veya mevcut olmadığı durum.

[]:

Başarıyla kontrol edilmiş ancak eleman bulunmayan liste.

0:

Gerçek sayısal sıfır değeri.

false:

Geçerli bir olumsuz mantıksal değer.

"":

Boş metin. Alanın anlamına göre null olarak
normalleştirilebilir.

Örneğin kullanıcı hiç film izlememişse izleme sayısı
gerçekten 0 olabilir.

Bir filmin bütçesi bilinmiyorsa bütçe alanı null olmalıdır.

## 26. Tarih ve Zaman Dönüşümleri

Tam tarihler ISO 8601 biçiminde işlenecektir.

    YYYY-MM-DD

Tarih ve saat bilgileri UTC olarak yönetilecektir.

    YYYY-MM-DDTHH:mm:ssZ

Yalnızca yıl veya ay bilgisi bulunan tarihlerde
mevcut hassasiyet korunacaktır.

Eksik tarih bileşenleri tahmin edilerek
tamamlanmayacaktır.

Kullanıcıya gösterilecek tarihler, tercih edilen dil
ve saat dilimine göre biçimlendirilebilecektir.

MongoDB fiziksel tarih alanları için BSON Date tipi
kullanımı değerlendirilecektir.

## 27. Dil, Ülke ve Para Birimi Normalizasyonu

### 27.1. Dil Kodları

| Kaynak Değer | Hedef Değer |
|---|---|
| eng | en |
| tur | tr |
| fre | fr |
| ger | de |
| spa | es |
| ita | it |
| por | pt |

Kaynak dil kodları gerektiğinde ISO 639 standartları
arasında dönüştürülecektir.

Karşılığı bulunmayan dil kodları kaybedilmeyecektir.

### 27.2. Ülke Kodları

Ülke kodları ISO 3166-1 alpha-2 biçiminde saklanacaktır.

| Ülke | Kod |
|---|---|
| Türkiye | TR |
| Amerika Birleşik Devletleri | US |
| Birleşik Krallık | GB |
| Almanya | DE |
| Fransa | FR |

### 27.3. Para Birimleri

Para birimleri ISO 4217 kodlarıyla saklanacaktır.

| Para Birimi | Kod |
|---|---|
| Amerikan Doları | USD |
| Türk Lirası | TRY |
| Euro | EUR |
| İngiliz Sterlini | GBP |

Farklı para birimlerinde bulunan finansal veriler
doğrudan toplanmayacak veya karşılaştırılmayacaktır.

Para birimi dönüşümü yapılırsa kur, kur tarihi ve
kur kaynağı bilgileri korunacaktır.

## 28. Görsel ve URL Dönüşümleri

### 28.1. TMDb Görselleri

Genel bağlantı biçimi:

    {image_base_url}/{image_size}/{image_path}

Örnek:

    https://image.tmdb.org/t/p/w500/{poster_path}

Görsel boyutları TMDb yapılandırma bilgileriyle
uyumlu şekilde seçilecektir.

URL oluşturulurken tekrar eden eğik çizgiler
engellenecektir.

### 28.2. Open Library Kapakları

    https://covers.openlibrary.org/b/id/{cover_id}-L.jpg

### 28.3. Google Books Kapakları

    volumeInfo.imageLinks.thumbnail

### 28.4. Spotify Görselleri

    images[].url

Spotify görselleri ilgili kullanım koşulları kapsamında
canlı yanıt üzerinden gösterilecektir.

### 28.5. Genel URL Kuralları

- Geçerli URL biçimi kontrol edilecektir.
- Güvenli HTTPS adresleri tercih edilecektir.
- API anahtarları içeren URL'ler loglara yazılmayacaktır.
- Bilinmeyen harici adreslere kontrolsüz backend isteği
  gönderilmeyecektir.
- Eksik görseller için varsayılan görseller kullanılabilecektir.

## 29. Tekrar Eden Kayıtların Yönetimi

Temel tekrar kontrol anahtarları:

| Veri Grubu | Kontrol Anahtarı |
|---|---|
| movies | tmdb_id |
| people | Harici kişi kimlikleri |
| books | open_library_id |
| book_editions | Kaynak baskı kimliği |
| authors | open_library_id |
| genres | tmdb_id |
| companies | tmdb_id |
| soundtracks | musicbrainz_release_id |
| tracks | soundtrack_id + disc_number + track_number |
| movie_availability | movie_id + provider_id + region + access_type |
| favorites | user_id + movie_id |
| watchlist_items | watchlist_id + movie_id |
| reviews | user_id + movie_id |
| marathon_progress | user_id + marathon_id + marathon_version |

Opsiyonel kimlikler için uygun kısmi benzersiz
indeksler değerlendirilecektir.

İsim benzerliği nedeniyle farklı filmler,
kişiler veya kitaplar tek bir kayıtta
birleştirilmeyecektir.

## 30. MongoDB Veri Yükleme Kuralları

Yeni bir kayıt için öncelikle benzersiz kaynak
kimliği üzerinden mevcut belge aranacaktır.

Kayıt bulunmuyorsa:

    Insert

Kayıt bulunuyorsa:

    Update

Bu işlemler uygun durumlarda upsert yöntemiyle
gerçekleştirilecektir.

Örnek Python / PyMongo mantığı:

```python
collection.update_one(
    {"tmdb_id": movie["tmdb_id"]},
    {
        "$set": validated_fields,
        "$setOnInsert": {
            "created_at": current_time
        }
    },
    upsert=True
)
```

validated_fields içerisinde yalnızca doğrulanmış
ve güncellenmesine izin verilen alanlar bulunacaktır.

### 30.1. Idempotent ETL

Aynı ETL işleminin birden fazla kez çalıştırılması
kontrolsüz şekilde tekrar eden kayıt oluşturmamalıdır.

Bunun için:

- Benzersiz indeksler
- Upsert işlemleri
- Kaynak kayıt kimlikleri
- İşlem sürümleri
- Güncelleme kontrolleri

kullanılacaktır.

created_at ilk ekleme tarihinde korunacaktır.

updated_at geçerli veri güncellemelerinde değiştirilecektir.

## 31. Veri Yükleme Sırası

Bağımlı veri kayıtlarının doğru şekilde
oluşturulabilmesi için önerilen yükleme sırası:

1. Veri kaynağı tanımları
2. Film türleri
3. Anahtar kelimeler
4. Yapım şirketleri
5. Film serileri
6. Filmler
7. Kişiler
8. Film-kişi ilişkileri
9. Film puanları ve finansal bilgiler
10. Film videoları
11. Yazarlar
12. Kitaplar
13. Kitap baskıları
14. Film-kitap ilişkileri
15. İzinli müzik albümleri
16. İzinli müzik kayıtları
17. Film-müzik ilişkileri
18. Yayın platformları
19. Film yayın bilgileri
20. Ödüller ve adaylıklar
21. Analitik veriler

Film ve film serileri arasındaki karşılıklı referanslar
temel belgeler oluşturulduktan sonra ikinci bir ilişki
güncellemesiyle tamamlanabilecektir.

Kullanıcı verileri harici veri kaynaklarından yapılan
ETL işlemleriyle üzerine yazılmayacaktır.

## 32. Veri Kökeni ve Kaynak Takibi

Her veri kaynağı için aşağıdaki bilgiler
gerektiğinde kaydedilecektir:

- source_name
- source_record_id
- source_fields
- fetched_at
- source_reference
- transformation_version
- verification_status

Örnek:

```json
{
    "entity_type": "movie",
    "source_name": "TMDb",
    "source_record_id": "157336",
    "source_fields": [
        "title",
        "budget",
        "revenue"
    ],
    "transformation_version": "1.0"
}
```

Gerçek veri çekme tarihi, sistem tarafından
işlem sırasında oluşturulacaktır.

Bu bilgiler data_provenance yapısı üzerinden
yönetilecektir.

## 33. ETL Hata Yönetimi

| Hata | İşlem |
|---|---|
| HTTP 400 | İstek parametrelerini kontrol et |
| HTTP 401 | Kimlik doğrulamasını kontrol et |
| HTTP 403 | Erişim izinlerini kontrol et |
| HTTP 404 | Kaynak bulunamadı olarak işle |
| HTTP 429 | Retry-After ve hız sınırlarını uygula |
| HTTP 500 | Kontrollü yeniden deneme |
| HTTP 502 | Kontrollü yeniden deneme |
| HTTP 503 | Kontrollü yeniden deneme |
| Timeout | Kontrollü yeniden deneme |
| Geçersiz JSON | Yanıt biçimini doğrula ve logla |
| Eksik zorunlu alan | Kalite kaydı oluştur |
| Kimlik çelişkisi | Manuel incelemeye al |
| MongoDB bağlantı hatası | İşlemi güvenli şekilde durdur veya yeniden dene |

Başarısız API istekleri geçerli mevcut verilerin
silinmesine neden olmayacaktır.

Geçici hatalarda exponential backoff yöntemi
kullanılabilecektir.

Önerilen başlangıç gecikmeleri:

    2 saniye
    4 saniye
    8 saniye
    16 saniye

Gerçek yeniden deneme süreleri API'nin Retry-After
değeri ve kaynak kullanım kurallarına göre ayarlanacaktır.

Kalıcı kimlik doğrulama hatalarında kontrolsüz
yeniden deneme yapılmayacaktır.

## 34. ETL Log Kuralları

Her ETL çalışması benzersiz run_id ile
tanımlanacaktır.

Kaydedilecek temel bilgiler:

- Pipeline adı
- Kaynak adı
- ETL aşaması
- Başlangıç ve bitiş zamanı
- Alınan kayıt sayısı
- Dönüştürülen kayıt sayısı
- Eklenen kayıt sayısı
- Güncellenen kayıt sayısı
- Atlanan kayıt sayısı
- Başarısız kayıt sayısı
- Yeniden deneme sayısı
- Hata kodu
- İşlem durumu

İşlem durumları:

- pending
- running
- success
- partial_success
- failed
- cancelled

API anahtarları, erişim jetonları, kullanıcı
parolaları ve diğer gizli bilgiler loglara
dahil edilmeyecektir.

## 35. Veri Kalitesi Kontrolleri

Kontrol edilecek temel kalite boyutları:

| Boyut | Açıklama |
|---|---|
| Completeness | Veri bütünlüğü ve doluluk |
| Accuracy | Veri doğruluğu |
| Consistency | Kaynaklar arası tutarlılık |
| Uniqueness | Kayıt benzersizliği |
| Validity | Veri biçimi ve değer geçerliliği |
| Timeliness | Veri güncelliği |

Örnek kalite metrikleri:

    completeness_rate =
        populated_required_fields / total_required_fields

    duplicate_rate =
        duplicate_records / total_records

    valid_record_rate =
        valid_records / total_records

    match_rate =
        matched_records / attempted_matches

Payda sıfır olduğunda ilgili kalite metriği
hesaplanmayacaktır.

Kalite ölçümlerinin hangi kayıt grubu üzerinde
hesaplandığı açıkça belirtilecektir.

## 36. Film Analitiği Veri Dönüşümleri

Analitik işlemler doğrulanmış film verileri üzerinden
gerçekleştirilecektir.

| Analitik Veri | Hesaplama |
|---|---|
| Ortalama IMDb puanı | Geçerli IMDb puanlarının ortalaması |
| Ortalama TMDb puanı | Geçerli TMDb puanlarının ortalaması |
| Türe göre film sayısı | Tür bazında film gruplama |
| Yıla göre film sayısı | Yayın yılı bazında gruplama |
| Ortalama film süresi | Geçerli sürelerin ortalaması |
| Toplam gişe | Uyumlu para birimindeki bilinen gişeler |
| Ortalama bütçe | Bilinen bütçelerin ortalaması |
| Yönetmen film sayısı | Benzersiz film ilişkileri |
| Oyuncu film sayısı | Benzersiz film ilişkileri |
| Ortak oyuncular | Oyuncu kümelerinin kesişimi |
| Ortak türler | Film türü kümelerinin kesişimi |

Eksik veriler ortalama hesaplamalarında sıfır olarak
kabul edilmeyecektir.

Analizlerde kullanılan veri kapsamı gerektiğinde
kullanıcıya bildirilecektir.

## 37. Film Maratonları Veri Dönüşümleri

### 37.1. En Yüksek IMDb Puanlı 100 Film

Önerilen işlem sırası:

1. Film türündeki yapımları seç.
2. Geçerli IMDb puanı bulunan filmleri seç.
3. Belirlenen minimum oy sayısını uygula.
4. IMDb puanına göre azalan sırala.
5. Eşit puanlarda oy sayısını değerlendir.
6. Gerekirse sabit bir kimlik üzerinden sıralamayı tamamla.
7. İlk 100 filmi seç.
8. Maraton liste sürümünü oluştur.

Bu liste IMDb'nin resmi Top 250 listesi olarak
sunulmayacaktır.

Minimum oy sayısı geliştirme aşamasında belirlenecektir.

### 37.2. En Yeni 100 Film

1. Geçerli yayın tarihi bulunan filmleri seç.
2. Henüz yayınlanmamış filmleri hariç tut.
3. Yayın tarihine göre azalan sırala.
4. Eşit tarihlerde sabit sıralama kriteri uygula.
5. İlk 100 filmi seç.
6. Maraton liste sürümünü oluştur.

### 37.3. Film Serisi Maratonları

Film serileri ve sinema evrenleri için:

- Vizyon sırası
- Hikâye kronolojisi
- Manuel doğrulanmış izleme sırası

gibi sıralama seçenekleri kullanılabilecektir.

### 37.4. Maraton İlerleme Dönüşümü

    progress_percentage =
        (completed_count / total_count) * 100

Bir filmin aynı maraton kapsamında birden fazla kez
tamamlanmış sayılması engellenecektir.

İlerleme kayıtları ilgili maraton sürümüyle
ilişkilendirilecektir.

## 38. İzleme Günlüğü ve Kullanıcı İstatistikleri

Kullanıcı izleme kayıtları watch_history üzerinden
analitik verilere dönüştürülecektir.

| Hedef Alan | Hesaplama |
|---|---|
| total_watch_count | İzleme kayıtlarının sayısı |
| unique_movies_watched | Benzersiz tamamlanan film sayısı |
| total_watch_minutes | Bilinen izleme sürelerinin toplamı |
| rewatch_count | Tekrar izleme kayıtları |
| average_rating | Geçerli kullanıcı puanlarının ortalaması |
| favorite_genres | İzleme sayılarına göre film türleri |
| most_watched_directors | Yönetmen ilişkilerinin gruplandırılması |
| most_watched_actors | Oyuncu ilişkilerinin gruplandırılması |
| monthly_watch_counts | Aya göre izleme sayısı |
| completed_marathons | Tamamlanan maraton sayısı |

Tamamlanmamış filmler ile tamamlanmış filmler
istatistiklerin anlamına göre ayrı değerlendirilecektir.

İzleme süresi bilinmeyen bir kayıt için filmin
tam süresi otomatik olarak izlenen süre kabul
edilmeyecektir.

## 39. Yıllık Sinema Özeti

Yıllık özet oluşturulurken:

1. Kullanıcının ilgili yıla ait izleme kayıtları seçilir.
2. Kullanıcının saat dilimi dikkate alınır.
3. Film izleme sayıları hesaplanır.
4. Benzersiz filmler belirlenir.
5. Toplam izleme süreleri hesaplanır.
6. En çok izlenen türler belirlenir.
7. En çok izlenen oyuncular ve yönetmenler belirlenir.
8. En yüksek puan verilen filmler seçilir.
9. En aktif ay belirlenir.
10. İlgili yılda tamamlanan maratonlar eklenir.

Yıllık özetler kullanıcıya ait özel verilerden
oluşturulacaktır.

Kullanıcının paylaşım tercihi olmadan kişisel
izleme geçmişi herkese açık hale getirilmeyecektir.

## 40. Akıllı Öneri Sistemi Veri Hazırlama

Öneri sistemi için kullanılabilecek izinli veriler:

- Film türleri
- Film açıklamaları
- Film anahtar kelimeleri
- Oyuncu ve yönetmen ilişkileri
- Kullanıcı favorileri
- Kullanıcı puanları
- İzleme geçmişi
- Kullanıcı tercihleri

### 40.1. İçerik Tabanlı Öneri

Film özellikleri sayısal veya metinsel temsillere
dönüştürülerek benzerlik hesaplanabilecektir.

### 40.2. İşbirlikçi Filtreleme

Yeterli kullanıcı etkileşimi oluştuğunda kullanıcı-film
etkileşim matrisleri oluşturulabilecektir.

### 40.3. Hibrit Öneri

İçerik tabanlı öneriler ve kullanıcı etkileşimlerine
dayalı öneriler birleştirilebilecektir.

Yeni kullanıcılar için popülerlik ve açıkça
belirtilen film tercihleri kullanılabilecektir.

Spotify içerikleri yapay zekâ ve makine öğrenmesi
model girdilerine dahil edilmeyecektir.

Diğer dış kaynak verileri için de model kullanımı
izinleri ayrıca doğrulanacaktır.

## 41. Yapay Zekâ Destekli Film Arama

Kullanıcının doğal dildeki arama ifadesinden
aşağıdaki bilgiler çıkarılabilecektir:

- Film türü
- Tema
- Yayın yılı aralığı
- Oyuncu veya yönetmen
- Dil
- Ülke
- Film süresi
- Yayın platformu
- Puan aralığı

Örnek kullanıcı sorgusu:

    Uzayda geçen, bilim kurgu türünde,
    2010 sonrasında yayınlanan filmler.

Örnek filtre dönüşümü:

```json
{
    "genres": ["Science Fiction"],
    "keywords": ["space"],
    "release_year": {
        "gt": 2010
    }
}
```

Semantik arama için uygun lisansa sahip metinlerden
embedding vektörleri üretilebilecektir.

Embedding modeli, model sürümü ve kaynak alanlar
kaydedilecektir.

Kullanıcı arama metinleri zorunlu olmadıkça kalıcı
olarak saklanmayacaktır.

## 42. Mini Oyun Veri Dönüşümleri

Oyun soruları doğrulanmış film ve kişi
verilerinden üretilecektir.

| Oyun Türü | Kullanılacak Veri |
|---|---|
| Film tahmin etme | Film adı ve açıklaması |
| Oyuncu tahmin etme | Kişi adı ve filmografisi |
| Yönetmen tahmin etme | Yönetmen-film ilişkisi |
| Vizyon yılı tahmini | release_year |
| Afişten film tahmini | Kullanımına izin verilen afiş |
| Higher or Lower | Aynı kaynağa ait film puanları |

Yanlış veya eksik verilerden oyun sorusu
oluşturulmayacaktır.

Çoktan seçmeli sorularda tekrar eden seçenekler
engellenecektir.

Birden fazla geçerli cevabı olan sorular
otomatik olarak tek cevaplı soru şeklinde
sunulmayacaktır.

Doğru cevaplar backend tarafında doğrulanacaktır.

## 43. Veri Güncelleme ve Önbellekleme

| Veri Türü | Önerilen Strateji |
|---|---|
| Film detayları | Periyodik veya ihtiyaç halinde |
| Yeni filmler | Günlük kontrol |
| Popüler filmler | Günlük kontrol |
| IMDb puanları | Veri seti güncellemelerine göre |
| TMDb puanları | Periyodik kontrol |
| Kişi bilgileri | Daha seyrek güncelleme |
| Kitap bilgileri | İhtiyaç halinde güncelleme |
| Yayın platformları | Sık güncelleme |
| Ödüller | Dönemsel güncelleme |
| Spotify | Canlı veya izinli geçici önbellek |
| MusicBrainz | Erişim ve lisans koşullarına göre |
| Kullanıcı istatistikleri | Kullanıcı işlemi veya sorgu sonrasında |

Bu güncelleme aralıkları API kotaları, lisans koşulları
ve performans testleri sonucunda kesinleştirilecektir.

İlk ETL çalışmasında bütün kaynakların tamamını
indirmek yerine kontrollü bir başlangıç film kümesi
üzerinde çalışılacaktır.

## 44. Veri Güvenliği ve Lisans Kuralları

- API anahtarları .env dosyasından okunacaktır.
- Gizli bilgiler GitHub'a yüklenmeyecektir.
- Client Secret değerleri frontend tarafına aktarılmayacaktır.
- Kullanıcı parolaları güvenli şekilde hashlenerek saklanacaktır.
- Kullanıcı verilerine yetkisiz erişim engellenecektir.
- ETL loglarında gizli bilgiler bulunmayacaktır.
- Kaynakların lisans koşullarına uyulacaktır.
- Spotify içerikleri izinsiz toplu veri tabanına
  dönüştürülmeyecektir.
- IMDb verilerinin yeniden dağıtılması ve herkese açık
  kullanımına ilişkin izinler ayrıca değerlendirilecektir.
- Box Office Mojo otomatik veri toplama kaynağı
  olarak kullanılmayacaktır.
- TMDb ve JustWatch kaynak gösterme koşullarına uyulacaktır.
- Görsel, video ve kitap içeriklerinin kullanım hakları
  ayrıca kontrol edilecektir.

API erişiminin başarılı olması, ilgili içeriğin her
amaçla depolanmasına veya dağıtılmasına izin verildiği
anlamına gelmemektedir.

## 45. ETL Test Senaryoları

| Test Senaryosu | Beklenen Sonuç |
|---|---|
| TMDb film verisi dönüştürme | Geçerli hedef film kaydı |
| IMDb ve TMDb kimlik eşleştirme | Aynı filmin doğru bulunması |
| Aynı filmin tekrar yüklenmesi | Yeni tekrar kayıt oluşmaması |
| Eksik bütçe bilgisi | null |
| IMDb eksik değer işleme | \N değerinin null yapılması |
| Kitap baskısı eşleştirme | Doğrulanmış eser-baskı ilişkisi |
| Geçersiz ISBN | Kalite kaydı |
| Film-kitap ilişkisi | Kaynakla doğrulanmış ilişki |
| Eksik yayın platformu verisi | Belirsizlik durumunun korunması |
| API 429 hatası | Kontrollü yeniden deneme |
| API 503 hatası | Mevcut verinin korunması |
| Geçersiz JSON | Yanıtın reddedilmesi ve hata kaydı |
| MongoDB tekrar yükleme | Idempotent işlem |
| Farklı para birimlerinde gişe | Kontrolsüz hesaplamanın engellenmesi |
| Maraton liste güncellemesi | Kullanıcı ilerlemesinin korunması |
| Spotify erişim jetonu süresi dolması | Yeni jeton alınması |
| Gizli bilgi kontrolü | Loglarda anahtar bulunmaması |
| Kullanım izni olmayan veri | Kalıcı yüklemenin engellenmesi |

## 46. Uygulama Durumu

Bu belge planlanan veri eşleştirme ve dönüştürme
kurallarını tanımlamaktadır.

Henüz ETL kodları geliştirilmemiştir.

| Kaynak | Durum |
|---|---|
| TMDb Film Detayları | API testi başarılı |
| TMDb Finansal Veriler | API testi başarılı |
| TMDb Watch Providers | API testi başarılı |
| IMDb Dataset | İşleme testi bekliyor |
| Open Library | API testi başarılı |
| Google Books | API testi başarılı |
| Spotify | API testi başarılı |
| Wikidata | API testi başarılı |
| MusicBrainz | Tekrar test edilecek |
| Box Office Mojo | Manuel referans |

Henüz test edilmemiş endpoint ve veri alanları
geliştirme aşamasında doğrulanacaktır.

## 47. Sonuç

Bu belge CineNexus projesinin veri entegrasyonu,
ETL geliştirme, veri temizleme, veri doğrulama
ve MongoDB veri yükleme süreçlerine temel
oluşturmaktadır.

ETL süreçleri Python, Pandas, Requests veya HTTPX
ve PyMongo kullanılarak geliştirilecektir.

Veri modeli ve eşleştirme kuralları, gerçek veri
üzerinde yapılacak testler sonucunda gerektiğinde
güncellenecektir.

İlgili belgeler:

- data_sources.md
- data_dictionary.md
- data_mapping.md
## 4.4 ara çıktı tipleri

[Normalizasyon](data_normalization.md) sırasında runtime alanı dakika birimini açıkça belirten runtime_minutes sütununa yansıtılır. Özgün runtime korunur. Bütçe ve gelir için veri sözlüğünde hedeflenen Long depolama kararı öncesinde hassasiyet kaybını önlemek üzere Decimal kullanılır. Yalnız yıl ve yıl-ay değerleri metin ve hassasiyet alanıyla taşınır. Bu ara gösterimler depolama şemasını değiştirmez.

## 4.5 ve 4.6 mantıksal referansları

Film için film:tmdb:<id>, kişi için person:tmdb:<id> kullanılır. Bunlar uygulama içindeki kaynak referanslarıdır. Veri sözlüğünde gelecekteki depolama için öngörülen ObjectId değerleri bu aşamalarda üretilmez. Kaynak credit_type alanı cast veya crew değerini korur. role alanı cast, director veya crew olarak türetilir. [Film birleştirme](movie_matching.md) ve [kişi bağlantıları](movie_person_relationships.md) belgelerinde seçim ve doğrulama kuralları yer alır.

## 4.7 ve 4.8 ilişki kanıtları

[Kitap uyarlamaları](book_adaptation_matching.md) P144 kaynak ilişkisini edebi sınıfla doğrular. ISBN baskı katmanında kullanılır. [Film müzikleri](soundtrack_matching.md) P406 albüm ilişkisini, P86 besteciyi ve P436 albüm grubunu taşır. Filmde kullanım kanıtı ayrı saklanır. Tüm kimlikler kaynak kapsamındadır.

## 4.9 · 17 Aralık 2026

Film TMDb kimliği, provider_id, region ve access_type ilişkiyi belirler. observed_at gözlem zamanıdır. watch_url TMDb ülke sayfasına yönlendirir. [Doğrulama](provider_matching.md)

## 4.10 · 17 Aralık 2026

4.5 movies kayıtları ile 4.6–4.9 grafiklerini validate girdilerine aktar. Hata konumları bölüm ve sıfır tabanlı satır sırasıdır. Kaynak satırları değiştirilmez. [Kontroller](validation.md)

## 5.2 · 17 Aralık 2026

Dönüşüm çıktıları ve hedef koleksiyonların eşlemesi aşağıdaki tasarımda yer alır. Önceki yükleme sırası kavramsal veri gruplarını anlatır. Yalnız IMDb kimliği olan filmler için tmdb_id üzerinden verilen örnek tek başına yeterli değildir. Gözlem geçmişi ve baskı kimlikleri ayrı değerlendirilir. [Koleksiyon tasarımı](mongodb_collections.md)

## 5.3 · 17 Aralık 2026

4.5–4.10 anahtarları fiziksel belgeye doğrudan kopyalanmaz. Örneğin film:tmdb:… metni movies._id referansına, sağlayıcı numarası watch_providers._id referansına çözülür. Dönüşümdeki source ve sources ham nesneleri taşınmaz. Sözlük farkları, alanlar ve doğrulama sınırları şema belgesindedir. [18 koleksiyonun şeması](mongodb_schema.md)

## 5.4–5.8 · 17 Aralık 2026

[Etkin yükleme profili](mongodb_load.md) P4947 ve P345 ile filmleri, P57 ve P4985 ile yönetmenleri teyit eder. P144, P31, P50 ve tek anlamlı P577 eser, yazarlık ve yayın yılını sağlar. P406, P436, P86 ve P434 albüm ve besteci bağlantılarını oluşturur. Film, eser ve kişi bağlantılarında dahili ObjectId kullanılır. Platform sorgusu kalıcı içerik oluşturmaz.
