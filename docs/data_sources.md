
# CineNexus – Veri Kaynakları Dokümantasyonu

## 1. Amaç

CineNexus, farklı veri kaynaklarından elde edilen sinema, kitap,
müzik ve dijital yayın verilerini bütünleştiren bir web uygulamasıdır.

Bu belge, projede kullanılacak veri kaynaklarını, erişim yöntemlerini,
veri alanlarını, kullanım koşullarını ve API test sonuçlarını tanımlar.

## 2. Veri Kaynakları Özeti

| Kaynak | Veri Türü | Erişim Yöntemi | Durum |
|---|---|---|---|
| TMDb | Film ve kişi verileri | REST API | Başarılı |
| IMDb | Film puanları ve kimlikleri | TSV Dataset | İncelendi |
| JustWatch | Dijital yayın platformları | TMDb API | Başarılı |
| Open Library | Kitap verileri | REST API | Başarılı |
| Google Books | Kitap detayları | REST API | Başarılı |
| Spotify | Film müzikleri | REST API | Başarılı |
| MusicBrainz | Müzik meta verileri | REST API | Beklemede |
| Wikidata | Veri ilişkileri | SPARQL | Başarılı |
| Box Office Mojo | Gişe verileri | Manuel referans | İncelendi |

## 3. TMDb (The Movie Database)

### Kullanım Amacı

- Film detayları
- Oyuncu ve yönetmen profilleri
- Film afişleri ve arka plan görselleri
- Fragmanlar
- Film türleri ve anahtar kelimeler
- Yapım şirketleri
- Bütçe ve gişe gelirleri
- Film serileri
- Benzer filmler ve öneriler
- Film keşfetme ve filtreleme

### Erişim Bilgileri

- Base URL: https://api.themoviedb.org/3
- Image Base URL: https://image.tmdb.org/t/p/
- Kimlik doğrulama: Bearer Token
- Veri formatı: JSON

### Environment Değişkenleri

- TMDB_API_KEY
- TMDB_ACCESS_TOKEN
- TMDB_BASE_URL
- TMDB_IMAGE_BASE_URL

### Kullanılacak Endpoint'ler

| Method | Endpoint | Açıklama |
|---|---|---|
| GET | /movie/{movie_id} | Film detayları |
| GET | /movie/{movie_id}/credits | Oyuncu ve ekip bilgileri |
| GET | /movie/{movie_id}/videos | Fragman ve videolar |
| GET | /movie/{movie_id}/images | Film görselleri |
| GET | /movie/{movie_id}/keywords | Anahtar kelimeler |
| GET | /movie/{movie_id}/similar | Benzer filmler |
| GET | /movie/{movie_id}/recommendations | Film önerileri |
| GET | /movie/{movie_id}/external_ids | Harici kaynak kimlikleri |
| GET | /movie/{movie_id}/watch/providers | Yayın platformları |
| GET | /person/{person_id} | Kişi detayları |
| GET | /person/{person_id}/movie_credits | Filmografi |
| GET | /person/{person_id}/external_ids | Kişi harici kimlikleri |
| GET | /collection/{collection_id} | Film serileri |
| GET | /genre/movie/list | Film türleri |
| GET | /company/{company_id} | Yapım şirketi detayları |
| GET | /discover/movie | Film keşfetme ve filtreleme |
| GET | /search/movie | Film arama |
| GET | /search/person | Kişi arama |
| GET | /movie/popular | Popüler filmler |
| GET | /movie/top_rated | Yüksek puanlı filmler |
| GET | /movie/upcoming | Yakında yayınlanacak filmler |
| GET | /movie/now_playing | Vizyondaki filmler |
| GET | /trending/movie/{time_window} | Trend filmler |

### Temel Veri Alanları

- id
- imdb_id
- title
- original_title
- overview
- tagline
- release_date
- runtime
- genres
- budget
- revenue
- popularity
- vote_average
- vote_count
- poster_path
- backdrop_path
- original_language
- spoken_languages
- production_companies
- production_countries
- belongs_to_collection
- status
- homepage

### Test Sonucu

Durum: Başarılı

Test edilen film: Interstellar

- TMDb ID: 157336
- IMDb ID: tt0816692
- Film detayları: Başarılı
- Bütçe ve gişe verileri: Başarılı
- Dijital yayın platformları: Başarılı

Diğer endpoint'ler geliştirme sırasında ayrıca test edilecektir.

### Kullanım Koşulları

- API anahtarları yalnızca backend tarafında kullanılacaktır.
- TMDb kaynak gösterme gerekliliklerine uyulacaktır.
- Ticari kullanımdan önce gerekli izinler değerlendirilecektir.
- Eksik bütçe ve gişe bilgileri gerçek sıfır olarak kabul edilmeyecektir.

### Dokümantasyon

https://developer.themoviedb.org/docs

## 4. IMDb

### Kullanım Amacı

- IMDb film puanları
- Oy sayıları
- Film sıralamaları
- Film maratonları
- Film ve kişi kimliklerinin eşleştirilmesi
- Sinema veri analitiği

### Erişim Bilgileri

- Erişim yöntemi: Dataset
- Dosya formatı: TSV.GZ
- İşleme aracı: Python / Pandas
- Veri adresi: https://datasets.imdbws.com/

### Kullanılması Planlanan Veri Setleri

| Dosya | İçerik | Öncelik |
|---|---|---|
| title.basics.tsv.gz | Temel yapım bilgileri | Yüksek |
| title.ratings.tsv.gz | Puanlar ve oy sayıları | Yüksek |
| title.crew.tsv.gz | Yönetmen ve senaristler | Orta |
| title.principals.tsv.gz | Başlıca oyuncu ve ekip | Orta |
| name.basics.tsv.gz | Kişi bilgileri | Orta |
| title.akas.tsv.gz | Alternatif yapım adları | Düşük |

### Temel Veri Alanları

- tconst
- nconst
- titleType
- primaryTitle
- originalTitle
- isAdult
- startYear
- endYear
- runtimeMinutes
- genres
- averageRating
- numVotes
- directors
- writers
- primaryName
- primaryProfession
- knownForTitles

### Veri Eşleştirme

IMDb tconst alanı, TMDb imdb_id alanı ile eşleştirilecektir.

Kişi kayıtlarında nconst alanı kullanılacaktır.

### Test Durumu

Veri setleri incelenmiştir.

Dosyaların Python ve Pandas ile okunması ve işlenmesi
ETL aşamasında doğrulanacaktır.

### Kullanım Koşulları

- Akademik prototipte kullanım için lisans koşulları kontrol edilecektir.
- Ham veri dosyaları GitHub'a yüklenmeyecektir.
- Herkese açık uygulama ve yeniden dağıtım için gerekli
  izinler ayrıca değerlendirilecektir.
- Eksik değerleri temsil eden \N ifadeleri null olarak işlenecektir.

### Dokümantasyon

https://developer.imdb.com/non-commercial-datasets/

## 5. JustWatch / TMDb Watch Providers

### Kullanım Amacı

- Filmlerin yayınlandığı dijital platformlar
- Ülkeye göre yayın seçenekleri
- Platform bazlı film filtreleme
- Abonelik, kiralama ve satın alma seçenekleri

### Erişim Bilgileri

JustWatch verilerine TMDb Watch Providers üzerinden erişilecektir.

Ayrı bir JustWatch API entegrasyonu şimdilik yapılmayacaktır.

### Environment Değişkenleri

- DEFAULT_WATCH_REGION
- DEFAULT_LANGUAGE

Varsayılan bölge: TR
Varsayılan dil: tr-TR

### Endpoint'ler

| Method | Endpoint |
|---|---|
| GET | /movie/{movie_id}/watch/providers |
| GET | /watch/providers/movie |
| GET | /watch/providers/regions |
| GET | /discover/movie |

### Temel Veri Alanları

- provider_id
- provider_name
- logo_path
- display_priority
- region
- flatrate
- rent
- buy
- free
- ads
- link

### Test Sonucu

Durum: Başarılı

Interstellar filmi için ülkelere göre dijital yayın
platformu bilgileri elde edilmiştir.

### Kullanım Koşulları

- JustWatch kaynak gösterme gerekliliğine uyulacaktır.
- Yayın bilgileri düzenli olarak güncellenecektir.
- API'nin döndürdüğü bağlantı, izleme seçenekleri sayfasına aittir.
- Doğrudan platform oynatma bağlantıları garanti edilmemektedir.
- Bölgesel yayın bilgileri birbirinden ayrı değerlendirilecektir.

### Dokümantasyon

https://developer.themoviedb.org/reference/movie-watch-providers

## 6. Open Library

### Kullanım Amacı

- Film uyarlamalarının kaynak kitapları
- Yazar bilgileri
- Kitap kapakları
- İlk yayın tarihleri
- Kitap serileri
- Kitap baskıları

### Erişim Bilgileri

- Base URL: https://openlibrary.org
- Covers URL: https://covers.openlibrary.org
- Kimlik doğrulama: Gerekli değil
- Veri formatı: JSON

### Environment Değişkenleri

- OPEN_LIBRARY_BASE_URL
- OPEN_LIBRARY_COVERS_URL

### Endpoint'ler

| Method | Endpoint | Açıklama |
|---|---|---|
| GET | /search.json | Kitap arama |
| GET | /works/{work_id}.json | Eser detayları |
| GET | /works/{work_id}/editions.json | Kitap baskıları |
| GET | /authors/{author_id}.json | Yazar detayları |
| GET | /isbn/{isbn}.json | ISBN üzerinden kitap arama |

### Temel Veri Alanları

- key
- title
- author_name
- author_key
- first_publish_year
- edition_count
- cover_i
- cover_edition_key
- language
- isbn
- series_name
- series_position
- ebook_access
- has_fulltext

### Test Sonucu

Durum: Başarılı

Test edilen kitap: Dune

- Yazar: Frank Herbert
- İlk yayın yılı: 1965
- Work ID: OL893414W
- Author ID: OL79034A
- Cover ID: 11481354

### Kullanım Koşulları

- API istek sınırlarına uyulacaktır.
- Toplu veri işlemlerinde uygun veri setleri değerlendirilecektir.
- Eser ve baskı kayıtları birbirinden ayrılacaktır.
- Kapak görsellerinin kullanım hakları ayrıca değerlendirilecektir.

### Dokümantasyon

https://openlibrary.org/developers/api

https://openlibrary.org/dev/docs/api/search

## 7. Google Books

### Kullanım Amacı

- Kitap açıklamaları
- ISBN bilgileri
- Kitap kapakları
- Yayınevi bilgileri
- Baskı tarihleri
- Kitap bağlantıları
- Önizleme ve erişim bilgileri

### Erişim Bilgileri

- Base URL: https://www.googleapis.com/books/v1
- Kimlik doğrulama: API Key
- Veri formatı: JSON

### Environment Değişkenleri

- GOOGLE_BOOKS_API_KEY
- GOOGLE_BOOKS_BASE_URL

### Endpoint'ler

| Method | Endpoint | Açıklama |
|---|---|---|
| GET | /volumes | Kitap arama |
| GET | /volumes/{volume_id} | Kitap detayları |

### Temel Veri Alanları

- id
- volumeInfo.title
- volumeInfo.authors
- volumeInfo.publisher
- volumeInfo.publishedDate
- volumeInfo.description
- volumeInfo.industryIdentifiers
- volumeInfo.pageCount
- volumeInfo.categories
- volumeInfo.imageLinks
- volumeInfo.language
- volumeInfo.previewLink
- volumeInfo.infoLink
- volumeInfo.canonicalVolumeLink
- saleInfo
- accessInfo

### Test Sonucu

Durum: Başarılı

Test edilen kitap: Dune

- Google Books ID: daWMEAAAQBAJ
- ISBN-13: 9780143111580
- ISBN-10: 0143111582
- Baskı tarihi: 2016-10-25

### Kullanım Koşulları

- API anahtarı backend tarafında saklanacaktır.
- API kota sınırlarına uyulacaktır.
- Kitabın ilk yayın yılı ile baskı tarihi ayrılacaktır.
- Sıfır olarak dönen bilinmeyen sayfa sayıları null yapılacaktır.
- Kitapların tam metinleri izinsiz depolanmayacaktır.
- Önizleme, görsel ve açıklama verilerinin kullanım koşullarına uyulacaktır.

### Dokümantasyon

https://developers.google.com/books/docs/v1/using

https://developers.google.com/books/terms

## 8. Spotify

### Kullanım Amacı

- Film müziği albümleri
- Film müziği parçaları
- Sanatçı bilgileri
- Albüm kapakları
- Albüm ve parça bağlantıları
- Spotify üzerinden dinleme seçenekleri

### Erişim Bilgileri

- Base URL: https://api.spotify.com/v1
- Token URL: https://accounts.spotify.com/api/token
- Kimlik doğrulama: OAuth 2.0
- Authentication Flow: Client Credentials
- Veri formatı: JSON

### Environment Değişkenleri

- SPOTIFY_CLIENT_ID
- SPOTIFY_CLIENT_SECRET
- SPOTIFY_BASE_URL
- SPOTIFY_TOKEN_URL

### Endpoint'ler

| Method | Endpoint | Açıklama |
|---|---|---|
| POST | /api/token | Access Token alma |
| GET | /search | Albüm ve parça arama |
| GET | /albums/{album_id} | Albüm detayları |
| GET | /albums/{album_id}/tracks | Albüm parçaları |
| GET | /tracks/{track_id} | Parça detayları |
| GET | /artists/{artist_id} | Sanatçı detayları |

Token isteği accounts.spotify.com adresine gönderilecektir.
Diğer istekler api.spotify.com adresine gönderilecektir.

### Temel Veri Alanları

- id
- name
- album_type
- artists
- images
- release_date
- total_tracks
- duration_ms
- track_number
- disc_number
- is_playable
- external_urls.spotify
- uri

### Test Sonucu

Durum: Başarılı

Test edilen albüm:
Interstellar Original Motion Picture Soundtrack Expanded Edition

- Sanatçı: Hans Zimmer
- Album ID: 3B61kSKTxlY36cYgzvf3cP
- Toplam parça: 30
- Access Token alma: Başarılı
- Albüm arama: Başarılı
- Albüm parçalarını getirme: Başarılı
- Spotify parça bağlantılarını alma: Başarılı

### Kullanım Koşulları

- Client Secret frontend tarafında kullanılmayacaktır.
- Access Token geçerlilik süresi kontrol edilecektir.
- Spotify içerikleri izinsiz indirilmeyecektir.
- Spotify içerikleri yapay zekâ modellerine aktarılmayacaktır.
- Spotify meta verileri kalıcı bir müzik veri tabanı
  oluşturmak için toplu olarak depolanmayacaktır.
- Geçici önbellekleme güncel geliştirici koşullarına uygun olacaktır.
- Kullanıcılara ilgili Spotify bağlantıları sunulacaktır.
- Herkese açık dağıtımdan önce uygulamanın erişim kapsamı
  ve Spotify geliştirici koşulları yeniden değerlendirilecektir.

### Dokümantasyon

https://developer.spotify.com/

https://developer.spotify.com/personal/documentation/policy

https://developer.spotify.com/terms

## 9. MusicBrainz

### Kullanım Amacı

- Film müziği meta verileri
- Albüm ve kayıt bilgileri
- Sanatçı kimlikleri
- Müzik kayıtlarının eşleştirilmesi
- Lisans kapsamında müzik veri tabanının zenginleştirilmesi

### Erişim Bilgileri

- Base URL: https://musicbrainz.org/ws/2
- Kimlik doğrulama: Herkese açık sorgular için gerekli değil
- Veri formatı: JSON

### Önerilen Environment Değişkenleri

- MUSICBRAINZ_BASE_URL
- MUSICBRAINZ_USER_AGENT

### Endpoint'ler

| Method | Endpoint | Açıklama |
|---|---|---|
| GET | /release-group | Albüm grubu arama |
| GET | /release | Albüm baskısı arama |
| GET | /recording | Müzik kaydı arama |
| GET | /artist | Sanatçı arama |
| GET | /release/{mbid} | Albüm baskısı detayları |

### Planlanan Veri Alanları

- mbid
- title
- artist-credit
- first-release-date
- release-group
- primary-type
- secondary-types
- length
- disambiguation
- tags
- relations

### Test Sonucu

Durum: Beklemede

API isteğinde sunucunun yoğun olduğunu belirten hata alınmıştır.

Tekrarlanan istek aynı sonucu vermiştir.

MusicBrainz entegrasyonu ilerleyen aşamalarda yeniden
test edilecektir.

### Kullanım Koşulları

- Saniyede en fazla bir API isteği gönderilecektir.
- User-Agent başlığında uygulama adı, sürümü ve iletişim
  bilgisi bulunacaktır.
- Sunucu hatalarında kontrollü yeniden deneme uygulanacaktır.
- Çekirdek ve tamamlayıcı verilerin lisansları ayrı
  ayrı değerlendirilecektir.

### Dokümantasyon

https://musicbrainz.org/doc/MusicBrainz_API

https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting

https://musicbrainz.org/doc/MusicBrainz_Database/License

## 10. Wikidata

### Kullanım Amacı

- Film ve kitap arasındaki uyarlama ilişkileri
- Harici veri kaynağı kimlikleri
- Oyuncu, yönetmen ve besteci ilişkileri
- Ödüller ve adaylıklar
- Eksik bütçe ve gişe bilgilerinin tamamlanması
- Veri kaynaklarının birbirleriyle eşleştirilmesi

### Erişim Bilgileri

- Base URL: https://www.wikidata.org
- SPARQL URL: https://query.wikidata.org/sparql
- Kimlik doğrulama: Gerekli değil
- Sorgu dili: SPARQL
- Veri formatı: JSON

### Environment Değişkenleri

- WIKIDATA_BASE_URL
- WIKIDATA_SPARQL_URL

### Kullanılması Planlanan Property'ler

| Property | Açıklama |
|---|---|
| P345 | IMDb ID |
| P4947 | TMDb Movie ID |
| P144 | Dayandığı eser |
| P57 | Yönetmen |
| P161 | Oyuncular |
| P86 | Besteci |
| P58 | Senarist |
| P50 | Yazar |
| P577 | Yayın tarihi |
| P136 | Tür |
| P2130 | Maliyet |
| P2142 | Gişe geliri |
| P166 | Alınan ödül |
| P1411 | Ödül adaylığı |
| P212 | ISBN-13 |
| P957 | ISBN-10 |
| P648 | Open Library ID |
| P675 | Google Books ID |

### Test Sonucu

Durum: Başarılı

Test edilen film: Dune (2021)

- IMDb ID: tt1160419
- Wikidata Film ID: Q60834962
- Wikidata Kitap ID: Q190192
- Kitap adı: Dune

Film ve kaynak kitap arasındaki P144 ilişkisi elde edilmiştir.

Film etiketi isim yerine Wikidata kimliği olarak dönmüştür.
Etiket eksiklikleri veri işleme aşamasında ele alınacaktır.

### Kullanım Koşulları

- Sorgular kontrollü şekilde gerçekleştirilecektir.
- Yapılandırılmış Wikidata verilerinin CC0 lisansı
  dikkate alınacaktır.
- Harici görsellerin lisansları ayrıca kontrol edilecektir.
- Eksik ve çelişkili bilgiler doğrulanacaktır.
- Finansal verilerde para birimi bilgisi korunacaktır.

### Dokümantasyon

https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service

## 11. Box Office Mojo

### Kullanım Amacı

- Gişe verilerinin manuel doğrulanması
- Finansal veri karşılaştırmaları
- Sinema sektörüne ilişkin referans bilgiler

### Erişim Bilgileri

- Web sitesi: https://www.boxofficemojo.com/
- Erişim yöntemi: Manuel referans
- API entegrasyonu: Planlanmıyor

### Kullanım Koşulları

- İzinsiz web scraping yapılmayacaktır.
- Otomatik veri toplama işlemlerine dahil edilmeyecektir.
- Ham veriler izinsiz kopyalanmayacak ve dağıtılmayacaktır.
- TMDb finansal verileri ana kaynak olarak kullanılacaktır.

## 12. Genel Veri Yönetimi Kuralları

- API anahtarları .env dosyasında saklanacaktır.
- Gizli bilgiler GitHub'a yüklenmeyecektir.
- Her veri kaynağının erişim sınırlarına uyulacaktır.
- Kalıcı depolama yalnızca ilgili lisans izin veriyorsa yapılacaktır.
- Veri kaynakları ve veri çekme tarihleri kaydedilecektir.
- Tekrar eden kayıtlar benzersiz kimliklerle kontrol edilecektir.
- Başarısız istekler ETL loglarına kaydedilecektir.
- Eksik değerler uygun durumlarda null olarak saklanacaktır.
- Veri kaynaklarına özgü puanlar birbirinden ayrı tutulacaktır.
- Gişe geliri ile bütçe arasındaki fark net kâr olarak
  değerlendirilmeyecektir.
- Yalnızca isim benzerliği ile kesin eşleştirme yapılmayacaktır.
- Kullanıcı verileri dış kaynak verilerinden ayrı yönetilecektir.

## 13. API Testlerinin Genel Durumu

| Test | Durum |
|---|---|
| TMDb API bağlantısı | Başarılı |
| TMDb film detayları | Başarılı |
| TMDb bütçe ve gişe verileri | Başarılı |
| TMDb Watch Providers | Başarılı |
| Open Library | Başarılı |
| Google Books | Başarılı |
| Spotify | Başarılı |
| MusicBrainz | Beklemede |
| Wikidata | Başarılı |

Başarılı test sayısı: 8/9

MusicBrainz testi sonraki aşamalarda tekrar gerçekleştirilecektir.
IMDb dosyalarının işlenmesi ETL aşamasında test edilecektir.

## 14. İlerleyen Aşamalarda Yapılacaklar

- Veri sözlüğünün hazırlanması
- Kaynaklar arası veri eşleştirme kurallarının oluşturulması
- MongoDB veri modelinin tasarlanması
- API istemcilerinin geliştirilmesi
- ETL süreçlerinin geliştirilmesi
- Veri temizleme ve doğrulama mekanizmalarının oluşturulması
- Veri güncelleme mekanizmasının geliştirilmesi
- Veri kalitesi kontrollerinin gerçekleştirilmesi
