# CineNexus – Veri Sözlüğü (Data Dictionary)

## 1. Amaç ve Kapsam

Bu belge, CineNexus uygulamasında kullanılacak veri alanlarını,
veri tiplerini, veri kaynaklarını, zorunluluk durumlarını ve
alanların kullanım amaçlarını tanımlar.

Veri sözlüğü aşağıdaki süreçlere temel oluşturacaktır:

- ETL süreçlerinin geliştirilmesi
- MongoDB veri modelinin oluşturulması
- Veri temizleme ve dönüştürme işlemleri
- Kaynaklar arası veri eşleştirme
- Backend API geliştirme
- Veri doğrulama ve kalite kontrolü
- Sinema veri analitiği
- Öneri sistemlerinin geliştirilmesi
- Kullanıcı işlemlerinin yönetilmesi

Bu belge mantıksal veri modelini tanımlar.
Fiziksel MongoDB koleksiyon yapısı, indeksler ve belge ilişkileri
veritabanı tasarımı aşamasında kesinleştirilecektir.

## 2. Veri Tipleri

| Veri Tipi | Açıklama | Örnek |
|---|---|---|
| String | Metinsel veri | Interstellar |
| Integer | Tam sayı | 169 |
| Long | Büyük tam sayı | 746606706 |
| Double | Ondalıklı sayı | 8.494 |
| Decimal128 | Hassas ondalıklı sayı | 4.52 |
| Boolean | Mantıksal değer | true |
| Date | Tarih bilgisi | 2014-11-04 |
| DateTime | Tarih ve saat bilgisi | UTC zaman damgası |
| Array | Birden fazla değerden oluşan liste | [Drama, Adventure] |
| Object | Alt alanlar içeren veri nesnesi | Film puanları |
| ObjectId | MongoDB belge kimliği | Benzersiz belge kimliği |
| Enum | Önceden belirlenmiş değerlerden biri | completed |
| Null | Eksik veya bilinmeyen veri | null |

## 3. Genel Veri Standartları

- Alan isimlerinde snake_case kullanılacaktır.
- MongoDB belge kimlikleri ObjectId tipinde olacaktır.
- Harici kaynak kimlikleri kendi veri tipleriyle korunacaktır.
- Tarih ve saat bilgileri UTC standardında saklanacaktır.
- Yalnızca yıl veya ay bilgisi bulunan tarihlerde tarih hassasiyeti
  ayrıca belirtilecektir.
- Eksik veriler uygun durumlarda null olarak saklanacaktır.
- Boş listeler ile bilinmeyen değerler birbirinden ayrılacaktır.
- Para birimleri ISO 4217 standardıyla ifade edilecektir.
- Ülke kodları ISO 3166-1 alpha-2 standardıyla ifade edilecektir.
- Dil kodları uygun ISO dil kodlarına dönüştürülecektir.
- Film süreleri dakika, müzik süreleri milisaniye olarak saklanacaktır.
- Harici kaynaklardan gelen puanlar birbirinden ayrı tutulacaktır.
- Verinin kaynağı ve güncellenme tarihi kaydedilecektir.
- Kalıcı depolama işlemleri veri kaynağının kullanım koşullarına
  uygun olarak gerçekleştirilecektir.

## 4. Film Verileri (movies)

Ana veri kaynağı: TMDb
Tamamlayıcı kaynaklar: IMDb, Wikidata

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Belge kimliği |
| tmdb_id | Integer | TMDb | Evet | Benzersiz TMDb film kimliği |
| imdb_id | String | TMDb / IMDb | Hayır | IMDb film kimliği |
| wikidata_id | String | Wikidata | Hayır | Wikidata film kimliği |
| title | String | TMDb | Evet | Film adı |
| original_title | String | TMDb | Hayır | Filmin orijinal adı |
| alternative_titles | Array | TMDb / IMDb | Hayır | Alternatif film adları |
| overview | String | TMDb | Hayır | Film açıklaması |
| tagline | String | TMDb | Hayır | Film sloganı |
| release_date | Date | TMDb | Hayır | Vizyon tarihi |
| release_year | Integer | Türetilmiş | Hayır | Vizyon yılı |
| runtime | Integer | TMDb | Hayır | Dakika cinsinden film süresi |
| original_language | String | TMDb | Hayır | Orijinal dil |
| spoken_languages | Array | TMDb | Hayır | Filmde konuşulan diller |
| origin_countries | Array | TMDb | Hayır | Filmin kaynak ülkeleri |
| production_countries | Array | TMDb | Hayır | Yapım ülkeleri |
| genre_ids | Array | TMDb | Hayır | Film türü kimlikleri |
| keyword_ids | Array | TMDb | Hayır | Anahtar kelime kimlikleri |
| company_ids | Array | TMDb | Hayır | Yapım şirketi kimlikleri |
| collection_id | Integer | TMDb | Hayır | Film serisi kimliği |
| poster_path | String | TMDb | Hayır | Film afişi dosya yolu |
| backdrop_path | String | TMDb | Hayır | Arka plan görseli yolu |
| homepage | String | TMDb | Hayır | Resmi web sitesi |
| status | String | TMDb | Hayır | Filmin yayın durumu |
| adult | Boolean | TMDb | Hayır | Yetişkin içerik işareti |
| popularity | Double | TMDb | Hayır | Popülerlik değeri |
| budget | Long | TMDb | Hayır | Yapım bütçesi |
| revenue | Long | TMDb | Hayır | Gişe geliri |
| currency | String | TMDb / Wikidata | Hayır | Para birimi |
| created_at | DateTime | Sistem | Evet | Kayıt oluşturulma tarihi |
| updated_at | DateTime | Sistem | Evet | Son güncelleme tarihi |

### Örnek Film Kaydı

{
    "tmdb_id": 157336,
    "imdb_id": "tt0816692",
    "title": "Interstellar",
    "original_title": "Interstellar",
    "release_date": "2014-11-04",
    "release_year": 2014,
    "runtime": 169,
    "genre_ids": [12, 18, 878],
    "original_language": "en",
    "budget": 165000000,
    "revenue": 746606706,
    "currency": "USD"
}

## 5. Film Puanları (movie_ratings)

IMDb ve TMDb puanları birbirinden bağımsız saklanacaktır.

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| movie_id | ObjectId | Sistem | Evet | İlgili film |
| tmdb_rating | Double | TMDb | Hayır | TMDb puanı |
| tmdb_vote_count | Integer | TMDb | Hayır | TMDb oy sayısı |
| imdb_rating | Double | IMDb | Hayır | IMDb puanı |
| imdb_vote_count | Integer | IMDb | Hayır | IMDb oy sayısı |
| community_rating | Double | CineNexus | Hayır | Kullanıcıların ortalama puanı |
| community_vote_count | Integer | CineNexus | Hayır | Kullanıcı oy sayısı |
| updated_at | DateTime | Sistem | Evet | Son güncelleme |

### Puan Kuralları

- IMDb puanı TMDb puanıyla değiştirilmeyecektir.
- Kaynak puanları ayrı ayrı gösterilecektir.
- Puanı bulunmayan filmlerde değer null olacaktır.
- CineNexus kullanıcı puanları dış kaynaklardan bağımsız olacaktır.
- Film sıralamalarında minimum oy sayısı filtresi uygulanabilecektir.

## 6. Finansal Veriler (movie_financials)

Ana kaynak: TMDb
Tamamlayıcı kaynak: Wikidata

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| movie_id | ObjectId | Sistem | Evet | İlgili film |
| budget | Long | TMDb / Wikidata | Hayır | Yapım bütçesi |
| revenue | Long | TMDb / Wikidata | Hayır | Gişe geliri |
| currency | String | Kaynak | Hayır | Para birimi |
| budget_source | String | Sistem | Hayır | Bütçe veri kaynağı |
| revenue_source | String | Sistem | Hayır | Gişe veri kaynağı |
| gross_difference | Long | Hesaplanan | Hayır | Gişe ve bütçe farkı |
| revenue_budget_ratio | Double | Hesaplanan | Hayır | Gişe / bütçe oranı |
| gross_return_percentage | Double | Hesaplanan | Hayır | Bütçeye göre brüt getiri yüzdesi |
| updated_at | DateTime | Sistem | Evet | Son güncelleme |

### Hesaplama Formülleri

gross_difference = revenue - budget

revenue_budget_ratio = revenue / budget

gross_return_percentage = ((revenue - budget) / budget) * 100

### Finansal Veri Kuralları

- Bütçe veya gişe değeri bilinmiyorsa null kullanılacaktır.
- Bütçe sıfır veya null ise bölme işlemi yapılmayacaktır.
- Farklı para birimleri doğrudan karşılaştırılmayacaktır.
- Gişe ve bütçe farkı gerçek net kâr olarak değerlendirilmeyecektir.
- Vergiler, pazarlama maliyetleri ve dağıtım giderleri bilinmediği
  için gerçek yatırım getirisi hesaplandığı iddia edilmeyecektir.

## 7. Kişi Verileri (people)

Oyuncular, yönetmenler, senaristler, yapımcılar ve besteciler
ortak bir kişi modeli üzerinden yönetilecektir.

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Belge kimliği |
| tmdb_id | Integer | TMDb | Hayır | TMDb kişi kimliği |
| imdb_id | String | IMDb / TMDb | Hayır | IMDb kişi kimliği |
| wikidata_id | String | Wikidata | Hayır | Wikidata kişi kimliği |
| name | String | TMDb | Evet | Kişinin adı |
| original_name | String | TMDb | Hayır | Orijinal adı |
| also_known_as | Array | TMDb | Hayır | Alternatif isimleri |
| biography | String | TMDb | Hayır | Biyografi |
| birthday | Date | TMDb | Hayır | Doğum tarihi |
| deathday | Date | TMDb | Hayır | Ölüm tarihi |
| place_of_birth | String | TMDb | Hayır | Doğum yeri |
| gender | Integer | TMDb | Hayır | Kaynaktaki cinsiyet kodu |
| known_for_department | String | TMDb | Hayır | Tanındığı çalışma alanı |
| professions | Array | IMDb / TMDb | Hayır | Meslekler |
| profile_path | String | TMDb | Hayır | Profil görseli |
| popularity | Double | TMDb | Hayır | Popülerlik |
| homepage | String | TMDb | Hayır | Resmi web sitesi |
| created_at | DateTime | Sistem | Evet | Oluşturulma tarihi |
| updated_at | DateTime | Sistem | Evet | Güncellenme tarihi |

### Kişi Kuralları

- Bir kişi birden fazla mesleğe sahip olabilir.
- Oyuncu ve yönetmen için aynı kişinin tekrar kaydı oluşturulmaz.
- Kişi eşleştirmelerinde yalnızca isim kullanılmaz.
- Bilinmeyen doğum veya ölüm tarihleri null olarak saklanır.

## 8. Film ve Kişi İlişkileri (movie_credits)

Bir film ile oyuncu, yönetmen veya diğer ekip üyeleri arasındaki
ilişkileri tanımlar.

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | İlişki kimliği |
| movie_id | ObjectId | Sistem | Evet | İlgili film |
| person_id | ObjectId | Sistem | Evet | İlgili kişi |
| credit_id | String | TMDb | Hayır | Kaynak ilişki kimliği |
| credit_type | Enum | TMDb | Evet | cast veya crew |
| character | String | TMDb | Hayır | Canlandırılan karakter |
| department | String | TMDb | Hayır | Çalışılan departman |
| job | String | TMDb | Hayır | Filmdeki görev |
| cast_order | Integer | TMDb | Hayır | Oyuncu gösterim sırası |

### Örnek Görevler

- Actor
- Director
- Writer
- Screenplay
- Producer
- Original Music Composer
- Director of Photography
- Editor

## 9. Film Türleri (genres)

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Belge kimliği |
| tmdb_id | Integer | TMDb | Evet | Tür kimliği |
| name | String | TMDb | Evet | Tür adı |
| localized_names | Object | TMDb / Sistem | Hayır | Farklı dillerde tür adları |

Örnek türler:

- Action
- Adventure
- Animation
- Comedy
- Crime
- Documentary
- Drama
- Fantasy
- Horror
- Mystery
- Romance
- Science Fiction
- Thriller

## 10. Anahtar Kelimeler (keywords)

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Belge kimliği |
| tmdb_id | Integer | TMDb | Evet | Anahtar kelime kimliği |
| name | String | TMDb | Evet | Anahtar kelime |

Kullanım alanları:

- Akıllı film arama
- Benzer film bulma
- İçerik tabanlı öneri sistemi
- Tematik film filtreleme
- Film analizi

## 11. Yapım Şirketleri (companies)

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Belge kimliği |
| tmdb_id | Integer | TMDb | Evet | Şirket kimliği |
| name | String | TMDb | Evet | Şirket adı |
| description | String | TMDb | Hayır | Şirket açıklaması |
| origin_country | String | TMDb | Hayır | Kaynak ülke |
| headquarters | String | TMDb | Hayır | Genel merkez |
| homepage | String | TMDb | Hayır | Resmi web sitesi |
| logo_path | String | TMDb | Hayır | Şirket logosu |
| parent_company_id | Integer | TMDb | Hayır | Ana şirket kimliği |

## 12. Film Serileri (movie_collections)

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Belge kimliği |
| tmdb_id | Integer | TMDb | Evet | Seri kimliği |
| name | String | TMDb | Evet | Seri adı |
| overview | String | TMDb | Hayır | Seri açıklaması |
| poster_path | String | TMDb | Hayır | Seri afişi |
| backdrop_path | String | TMDb | Hayır | Arka plan görseli |
| movie_ids | Array | TMDb / Sistem | Hayır | Serideki filmler |
| movie_count | Integer | Hesaplanan | Hayır | Film sayısı |

Not: Marvel Sinematik Evreni gibi birden fazla film serisini
kapsayan evrenler ayrıca maraton veya özel koleksiyon olarak
tanımlanabilecektir.

## 13. Film Videoları (movie_videos)

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| movie_id | ObjectId | Sistem | Evet | İlgili film |
| external_video_id | String | TMDb | Evet | Kaynak video kimliği |
| name | String | TMDb | Hayır | Video adı |
| key | String | TMDb | Evet | Video platformu kimliği |
| site | String | TMDb | Evet | YouTube vb. |
| type | String | TMDb | Hayır | Trailer, Teaser vb. |
| official | Boolean | TMDb | Hayır | Resmi video durumu |
| language | String | TMDb | Hayır | Video dili |
| published_at | DateTime | TMDb | Hayır | Yayın tarihi |
| video_url | String | Türetilmiş | Hayır | Video bağlantısı |

Videolar indirilmeyecek, ilgili platform üzerinden gösterilecektir.

## 14. Kitap Verileri (books)

Ana kaynak: Open Library
Tamamlayıcı kaynaklar: Google Books, Wikidata

Bu bölüm kitabın genel eser bilgilerini tanımlar.
Belirli baskılara ait bilgiler ayrı olarak yönetilecektir.

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Belge kimliği |
| open_library_id | String | Open Library | Hayır | Eser kimliği |
| wikidata_id | String | Wikidata | Hayır | Wikidata kimliği |
| title | String | Open Library | Evet | Kitap adı |
| original_title | String | Kaynaklar | Hayır | Orijinal kitap adı |
| author_ids | Array | Sistem | Hayır | Yazar kimlikleri |
| author_names | Array | Open Library | Hayır | Yazar isimleri |
| description | String | Google Books / Open Library | Hayır | Kitap açıklaması |
| first_publish_year | Integer | Open Library | Hayır | İlk yayın yılı |
| edition_count | Integer | Open Library | Hayır | Baskı sayısı |
| languages | Array | Open Library | Hayır | Mevcut diller |
| subjects | Array | Open Library | Hayır | Kitap konuları |
| cover_id | Integer | Open Library | Hayır | Kapak kimliği |
| cover_url | String | Kaynaklar | Hayır | Kapak bağlantısı |
| series_name | String | Open Library | Hayır | Kitap serisi |
| series_position | Integer | Open Library | Hayır | Seri sırası |
| info_url | String | Open Library | Hayır | Kitap detay bağlantısı |
| updated_at | DateTime | Sistem | Evet | Güncellenme tarihi |

### Örnek Kitap Kaydı

{
    "open_library_id": "OL893414W",
    "wikidata_id": "Q190192",
    "title": "Dune",
    "author_names": ["Frank Herbert"],
    "first_publish_year": 1965,
    "edition_count": 155,
    "cover_id": 11481354,
    "series_name": "Dune",
    "series_position": 1
}

## 15. Kitap Baskıları (book_editions)

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Baskı kimliği |
| book_id | ObjectId | Sistem | Evet | Bağlı olduğu eser |
| open_library_edition_id | String | Open Library | Hayır | Baskı kimliği |
| google_books_id | String | Google Books | Hayır | Google Books kimliği |
| title | String | Kaynaklar | Evet | Baskının adı |
| isbn_10 | String | Kaynaklar | Hayır | ISBN-10 |
| isbn_13 | String | Kaynaklar | Hayır | ISBN-13 |
| publisher | String | Google Books | Hayır | Yayınevi |
| published_date | String | Google Books | Hayır | Baskının yayın tarihi |
| date_precision | Enum | Sistem | Hayır | year, month veya day |
| page_count | Integer | Google Books | Hayır | Sayfa sayısı |
| language | String | Google Books | Hayır | Baskının dili |
| categories | Array | Google Books | Hayır | Kitap kategorileri |
| thumbnail_url | String | Google Books | Hayır | Kapak görseli |
| preview_url | String | Google Books | Hayır | Önizleme bağlantısı |
| info_url | String | Google Books | Hayır | Detay bağlantısı |
| saleability | String | Google Books | Hayır | Satış durumu |
| access_country | String | Google Books | Hayır | Erişim bilgisi ülkesi |
| viewability | String | Google Books | Hayır | Görüntüleme durumu |
| ebook_available | Boolean | Kaynaklar | Hayır | E-kitap erişim durumu |

### Kitap Baskısı Kuralları

- ISBN bir eserden ziyade belirli bir baskıyı tanımlayabilir.
- İlk yayın yılı ile baskının yayın tarihi karıştırılmayacaktır.
- ISBN değerleri String olarak saklanacaktır.
- Sayfa sayısı bilinmiyorsa null kullanılacaktır.
- Bölgesel satış ve erişim bilgileri güncel tutulacaktır.

## 16. Yazar Verileri (authors)

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Belge kimliği |
| open_library_id | String | Open Library | Hayır | Yazar kimliği |
| wikidata_id | String | Wikidata | Hayır | Wikidata kimliği |
| name | String | Open Library | Evet | Yazar adı |
| alternate_names | Array | Open Library | Hayır | Alternatif isimler |
| biography | String | Open Library | Hayır | Biyografi |
| birth_date | String | Open Library | Hayır | Doğum tarihi |
| death_date | String | Open Library | Hayır | Ölüm tarihi |
| photo_url | String | Kaynaklar | Hayır | Yazar görseli |
| info_url | String | Open Library | Hayır | Yazar profil bağlantısı |

## 17. Film-Kitap Uyarlama İlişkileri (movie_book_relations)

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | İlişki kimliği |
| movie_id | ObjectId | Sistem | Evet | Uyarlanan film |
| book_id | ObjectId | Sistem | Evet | Kaynak kitap |
| relation_type | Enum | Sistem | Evet | Uyarlama türü |
| source | String | Wikidata / Manuel | Evet | İlişkinin kaynağı |
| source_reference | String | Kaynak | Hayır | Kaynak bağlantısı |
| verification_status | Enum | Sistem | Evet | Doğrulama durumu |
| confidence_score | Double | Sistem | Hayır | Eşleştirme güven değeri |
| created_at | DateTime | Sistem | Evet | Oluşturulma tarihi |

### İlişki Türleri

- adaptation
- based_on
- inspired_by
- related_work

### Doğrulama Durumları

- verified
- pending
- rejected

Bir filmin aynı isimli bir kitaba sahip olması, tek başına
uyarlama ilişkisini kanıtlamaz.

## 18. Film Müziği Albümleri (soundtracks)

Kalıcı müzik meta verileri için MusicBrainz ve kullanımına
izin verilen diğer kaynaklar değerlendirilecektir.

Spotify verileri canlı entegrasyon veya izin verilen geçici
önbellekleme kapsamında kullanılacaktır.

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Albüm kimliği |
| musicbrainz_release_id | String | MusicBrainz | Hayır | Albüm baskısı kimliği |
| musicbrainz_release_group_id | String | MusicBrainz | Hayır | Albüm grubu kimliği |
| title | String | MusicBrainz | Evet | Albüm adı |
| artist_names | Array | MusicBrainz | Hayır | Sanatçılar |
| composer_ids | Array | Sistem | Hayır | Besteci kimlikleri |
| release_date | String | MusicBrainz | Hayır | Albüm yayın tarihi |
| album_type | String | Kaynaklar | Hayır | Albüm türü |
| total_tracks | Integer | Kaynaklar | Hayır | Parça sayısı |
| cover_url | String | İzinli kaynak | Hayır | Albüm kapağı |
| label | String | MusicBrainz | Hayır | Müzik şirketi |
| source | String | Sistem | Evet | Veri kaynağı |
| updated_at | DateTime | Sistem | Evet | Güncelleme tarihi |

## 19. Müzik Parçaları (tracks)

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Parça kimliği |
| soundtrack_id | ObjectId | Sistem | Evet | Albüm kimliği |
| musicbrainz_recording_id | String | MusicBrainz | Hayır | Kayıt kimliği |
| title | String | MusicBrainz | Evet | Parça adı |
| artist_names | Array | MusicBrainz | Hayır | Sanatçılar |
| duration_ms | Integer | MusicBrainz | Hayır | Parça süresi |
| track_number | Integer | MusicBrainz | Hayır | Albümdeki sıra |
| disc_number | Integer | MusicBrainz | Hayır | Disk numarası |
| isrc | String | İzinli kaynak | Hayır | Uluslararası kayıt kodu |
| source | String | Sistem | Evet | Veri kaynağı |

### Spotify Canlı Entegrasyon Alanları

Aşağıdaki alanlar Spotify API yanıtından alınarak arayüzde
kullanılabilecektir. Kalıcı depolama varsayılmamaktadır.

| Alan | Tip | Kaynak | Açıklama |
|---|---|---|---|
| spotify_album_id | String | Spotify | Albüm kimliği |
| spotify_track_id | String | Spotify | Parça kimliği |
| album_name | String | Spotify | Albüm adı |
| track_name | String | Spotify | Parça adı |
| artists | Array | Spotify | Sanatçılar |
| duration_ms | Integer | Spotify | Parça süresi |
| spotify_album_url | String | Spotify | Albüm bağlantısı |
| spotify_track_url | String | Spotify | Parça bağlantısı |
| image_url | String | Spotify | Albüm kapağı |
| is_playable | Boolean | Spotify | Oynatılabilirlik |
| market | String | Spotify | İlgili bölge |

Spotify meta verileri öneri modeli eğitmek veya bağımsız
bir müzik veri tabanı oluşturmak amacıyla kullanılmayacaktır.

## 20. Film-Müzik İlişkileri (movie_soundtrack_relations)

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| movie_id | ObjectId | Sistem | Evet | İlgili film |
| soundtrack_id | ObjectId | Sistem | Evet | İlgili albüm |
| relation_type | Enum | Sistem | Evet | Müzik ilişkisi |
| is_primary | Boolean | Sistem | Hayır | Ana soundtrack durumu |
| verification_status | Enum | Sistem | Evet | Doğrulama durumu |
| confidence_score | Double | Sistem | Hayır | Eşleştirme güven değeri |
| source | String | Sistem | Evet | İlişkinin kaynağı |

### İlişki Türleri

- original_soundtrack
- original_score
- expanded_edition
- additional_soundtrack

## 21. Dijital Yayın Platformları (watch_providers)

Ana kaynak: TMDb / JustWatch

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Belge kimliği |
| provider_id | Integer | TMDb | Evet | Platform kimliği |
| provider_name | String | TMDb | Evet | Platform adı |
| logo_path | String | TMDb | Hayır | Platform logosu |

### Film Yayın Bilgileri (movie_availability)

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| movie_id | ObjectId | Sistem | Evet | İlgili film |
| provider_id | Integer | TMDb | Evet | Platform kimliği |
| region | String | TMDb | Evet | Ülke kodu |
| access_type | Enum | TMDb | Evet | Erişim türü |
| display_priority | Integer | TMDb | Hayır | Gösterim önceliği |
| watch_url | String | TMDb | Hayır | İzleme seçenekleri bağlantısı |
| last_checked_at | DateTime | Sistem | Evet | Son kontrol tarihi |

### Erişim Türleri

- flatrate: Abonelik
- rent: Kiralama
- buy: Satın alma
- free: Ücretsiz
- ads: Reklam destekli

Varsayılan ülke Türkiye (TR) olacaktır.

Yayın bilgisi bulunmaması, filmin kesinlikle hiçbir platformda
bulunmadığı anlamına gelmez.

## 22. Ödüller ve Adaylıklar (awards)

Ana kaynak: Wikidata

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| _id | ObjectId | MongoDB | Evet | Belge kimliği |
| wikidata_id | String | Wikidata | Hayır | Ödül kimliği |
| name | String | Wikidata | Evet | Ödül adı |
| organization | String | Wikidata | Hayır | Ödülü veren kuruluş |
| description | String | Wikidata | Hayır | Ödül açıklaması |

### Ödül Sonuçları (award_results)

| Alan | Tip | Kaynak | Zorunlu | Açıklama |
|---|---|---|---|---|
| award_id | ObjectId | Sistem | Evet | İlgili ödül |
| movie_id | ObjectId | Sistem | Hayır | İlgili film |
| person_id | ObjectId | Sistem | Hayır | İlgili kişi |
| category | String | Wikidata | Hayır | Ödül kategorisi |
| year | Integer | Wikidata | Hayır | Ödül yılı |
| result | Enum | Wikidata | Evet | Kazandı veya aday |
| source_reference | String | Wikidata | Hayır | Kaynak bağlantısı |

En az bir movie_id veya person_id bulunmalıdır.

### Sonuç Türleri

- won
- nominated

## 23. Kullanıcı Hesapları (users)

Veri kaynağı: CineNexus

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | Kullanıcı kimliği |
| username | String | Evet | Benzersiz kullanıcı adı |
| email | String | Evet | E-posta adresi |
| password_hash | String | Evet | Hashlenmiş parola |
| display_name | String | Hayır | Görünen kullanıcı adı |
| avatar_url | String | Hayır | Profil görseli |
| bio | String | Hayır | Profil açıklaması |
| favorite_genre_ids | Array | Hayır | Sevilen film türleri |
| preferred_language | String | Hayır | Tercih edilen dil |
| preferred_region | String | Hayır | Tercih edilen ülke |
| role | Enum | Evet | Kullanıcı rolü |
| is_active | Boolean | Evet | Hesap durumu |
| is_verified | Boolean | Evet | E-posta doğrulama durumu |
| created_at | DateTime | Evet | Üyelik tarihi |
| updated_at | DateTime | Evet | Güncellenme tarihi |
| last_login_at | DateTime | Hayır | Son giriş tarihi |

### Kullanıcı Rolleri

- user
- moderator
- admin

### Güvenlik Kuralları

- Parolalar düz metin olarak saklanmayacaktır.
- Parolalar güvenli Argon2 hash algoritması ile korunacaktır.
- Kullanıcı e-postaları herkese açık gösterilmeyecektir.
- Yönetici işlemleri rol tabanlı yetkilendirmeye tabi olacaktır.
- Gizli kullanıcı bilgileri API yanıtlarında paylaşılmayacaktır.

## 24. Favoriler (favorites)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | Favori kaydı |
| user_id | ObjectId | Evet | Kullanıcı kimliği |
| movie_id | ObjectId | Evet | Film kimliği |
| created_at | DateTime | Evet | Favoriye ekleme tarihi |

Bir kullanıcı aynı filmi birden fazla kez favorilerine ekleyemez.

## 25. İzleme Listeleri (watchlists)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | Liste kimliği |
| user_id | ObjectId | Evet | Liste sahibi |
| name | String | Evet | Liste adı |
| description | String | Hayır | Liste açıklaması |
| visibility | Enum | Evet | Görünürlük durumu |
| created_at | DateTime | Evet | Oluşturulma tarihi |
| updated_at | DateTime | Evet | Güncellenme tarihi |

### İzleme Listesi Öğeleri (watchlist_items)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| watchlist_id | ObjectId | Evet | İlgili liste |
| movie_id | ObjectId | Evet | İlgili film |
| position | Integer | Hayır | Listedeki sıra |
| status | Enum | Evet | İzleme durumu |
| added_at | DateTime | Evet | Eklenme tarihi |

### İzleme Durumları

- planned
- watching
- completed
- dropped

### Görünürlük Türleri

- private
- public

## 26. Kullanıcı Değerlendirmeleri (reviews)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | Değerlendirme kimliği |
| user_id | ObjectId | Evet | Kullanıcı kimliği |
| movie_id | ObjectId | Evet | Film kimliği |
| rating | Double | Hayır | Kullanıcı puanı |
| review_text | String | Hayır | Kullanıcı yorumu |
| contains_spoiler | Boolean | Evet | Spoiler durumu |
| status | Enum | Evet | Yayın durumu |
| created_at | DateTime | Evet | Oluşturulma tarihi |
| updated_at | DateTime | Evet | Düzenlenme tarihi |

Puan aralığı 1–10 olacaktır.
Puan veya yorum alanlarından en az biri dolu olmalıdır.

## 27. Film İzleme Günlüğü (watch_history)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | İzleme kaydı |
| user_id | ObjectId | Evet | Kullanıcı kimliği |
| movie_id | ObjectId | Evet | İzlenen film |
| watched_at | DateTime | Evet | İzleme tarihi |
| watched_duration_minutes | Integer | Hayır | İzlenen süre |
| completed | Boolean | Evet | Tamamlanma durumu |
| is_rewatch | Boolean | Hayır | Tekrar izleme durumu |
| rating | Double | Hayır | İzleme sonrası puan |
| personal_notes | String | Hayır | Kişisel notlar |
| provider_id | Integer | Hayır | İzlenen platform |
| created_at | DateTime | Evet | Kayıt tarihi |

Bir kullanıcı aynı filmi farklı tarihlerde birden fazla kez
izleyebilir. Her izleme ayrı bir kayıt olarak tutulabilir.

## 28. Film Maratonları (marathons)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | Maraton kimliği |
| title | String | Evet | Maraton adı |
| description | String | Hayır | Maraton açıklaması |
| marathon_type | Enum | Evet | Maraton türü |
| cover_url | String | Hayır | Maraton görseli |
| movie_count | Integer | Evet | Film sayısı |
| total_runtime | Integer | Hayır | Toplam film süresi |
| ordering_type | Enum | Evet | Film sıralama türü |
| selection_criteria | Object | Hayır | Film seçim kriterleri |
| version | Integer | Evet | Liste sürümü |
| difficulty | Enum | Hayır | Maraton zorluğu |
| is_active | Boolean | Evet | Aktiflik durumu |
| created_at | DateTime | Evet | Oluşturulma tarihi |
| updated_at | DateTime | Evet | Güncellenme tarihi |

### Maraton Türleri

- imdb_top_rated
- latest_movies
- franchise
- chronological
- genre_based
- director_based
- actor_based
- award_winners
- custom

### Sıralama Türleri

- rating
- release_date
- chronological
- custom_order

### Maraton Örnekleri

- En yüksek IMDb puanlı 100 film
- En yeni 100 film
- Marvel filmleri kronolojik izleme maratonu
- Christopher Nolan film maratonu
- Oscar kazanan filmler maratonu
- Bilim kurgu filmleri maratonu

### Maraton Öğeleri (marathon_items)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| marathon_id | ObjectId | Evet | Maraton kimliği |
| movie_id | ObjectId | Evet | Film kimliği |
| position | Integer | Evet | İzleme sırası |
| version | Integer | Evet | Liste sürümü |

Dinamik maratonların film listesi sürümlenecektir.
Liste değişiklikleri mevcut kullanıcı ilerlemelerini
kontrolsüz şekilde değiştirmeyecektir.

## 29. Maraton İlerlemeleri (marathon_progress)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | İlerleme kimliği |
| user_id | ObjectId | Evet | Kullanıcı kimliği |
| marathon_id | ObjectId | Evet | Maraton kimliği |
| marathon_version | Integer | Evet | Başlanan liste sürümü |
| completed_movie_ids | Array | Evet | Tamamlanan filmler |
| completed_count | Integer | Evet | Tamamlanan film sayısı |
| total_count | Integer | Evet | Toplam film sayısı |
| progress_percentage | Double | Evet | Tamamlanma yüzdesi |
| status | Enum | Evet | Maraton durumu |
| started_at | DateTime | Evet | Başlama tarihi |
| completed_at | DateTime | Hayır | Tamamlanma tarihi |

### Maraton Durumları

- not_started
- in_progress
- completed
- abandoned

### İlerleme Hesaplaması

progress_percentage = (completed_count / total_count) * 100

Toplam film sayısı sıfırsa bölme işlemi yapılmayacaktır.

## 30. Film Karşılaştırma Verileri

Film karşılaştırmaları mevcut film, puan, finansal veri,
ödül ve kişi ilişkisi kayıtlarından üretilecektir.

| Alan | Tip | Kaynak | Açıklama |
|---|---|---|---|
| movie_ids | Array | Kullanıcı | Karşılaştırılan filmler |
| ratings | Object | IMDb / TMDb | Film puanları |
| vote_counts | Object | IMDb / TMDb | Oy sayıları |
| runtimes | Array | TMDb | Film süreleri |
| budgets | Array | Finansal veriler | Bütçeler |
| revenues | Array | Finansal veriler | Gişe gelirleri |
| revenue_budget_ratios | Array | Hesaplanan | Finansal oranlar |
| common_genres | Array | Hesaplanan | Ortak türler |
| common_cast | Array | Hesaplanan | Ortak oyuncular |
| award_counts | Array | Wikidata | Ödül sayıları |

Bu bilgiler ihtiyaç duyulduğunda hesaplanabilir.
Her karşılaştırmanın kalıcı olarak saklanması gerekmemektedir.

## 31. Oyuncu ve Yönetmen Karşılaştırma Verileri

| Alan | Tip | Kaynak | Açıklama |
|---|---|---|---|
| person_ids | Array | Kullanıcı | Karşılaştırılan kişiler |
| movie_count | Integer | Hesaplanan | Film sayısı |
| average_imdb_rating | Double | Hesaplanan | Ortalama IMDb puanı |
| average_tmdb_rating | Double | Hesaplanan | Ortalama TMDb puanı |
| total_box_office | Long | Hesaplanan | Bilinen filmlerin toplam gişesi |
| award_count | Integer | Wikidata | Bilinen ödül sayısı |
| nomination_count | Integer | Wikidata | Bilinen adaylık sayısı |
| most_common_genres | Array | Hesaplanan | En sık çalışılan türler |
| active_years | Array | Hesaplanan | Aktif kariyer yılları |
| common_movies | Array | Hesaplanan | Ortak filmler |
| frequent_collaborators | Array | Hesaplanan | Sık çalışılan kişiler |

Eksik filmografiler veya finansal veriler nedeniyle hesaplanan
sonuçların veri kapsamı kullanıcıya belirtilecektir.

## 32. Kullanıcı İstatistikleri (user_statistics)

Bu veriler ağırlıklı olarak izleme günlüğü üzerinden hesaplanacaktır.

| Alan | Tip | Kaynak | Açıklama |
|---|---|---|---|
| user_id | ObjectId | Sistem | Kullanıcı kimliği |
| total_watch_count | Integer | Hesaplanan | Toplam izleme sayısı |
| unique_movies_watched | Integer | Hesaplanan | Farklı film sayısı |
| total_watch_minutes | Long | Hesaplanan | Toplam izleme süresi |
| rewatch_count | Integer | Hesaplanan | Tekrar izleme sayısı |
| average_rating | Double | Hesaplanan | Ortalama kullanıcı puanı |
| favorite_genres | Array | Hesaplanan | En sık izlenen türler |
| most_watched_directors | Array | Hesaplanan | En çok izlenen yönetmenler |
| most_watched_actors | Array | Hesaplanan | En çok izlenen oyuncular |
| watched_countries | Array | Hesaplanan | İzlenen film ülkeleri |
| watched_languages | Array | Hesaplanan | İzlenen film dilleri |
| monthly_watch_counts | Array | Hesaplanan | Aylık film sayıları |
| completed_marathons | Integer | Hesaplanan | Tamamlanan maratonlar |
| updated_at | DateTime | Sistem | Son hesaplama tarihi |

## 33. Yıllık Sinema Özeti (yearly_summaries)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | Özet kimliği |
| user_id | ObjectId | Evet | Kullanıcı kimliği |
| year | Integer | Evet | Özet yılı |
| total_watch_count | Integer | Evet | Toplam izleme sayısı |
| unique_movies_watched | Integer | Evet | Farklı film sayısı |
| total_watch_minutes | Long | Evet | Toplam izleme süresi |
| top_genres | Array | Hayır | En çok izlenen türler |
| top_directors | Array | Hayır | En çok izlenen yönetmenler |
| top_actors | Array | Hayır | En çok izlenen oyuncular |
| highest_rated_movies | Array | Hayır | En yüksek puan verilen filmler |
| most_active_month | Integer | Hayır | En aktif ay |
| monthly_statistics | Array | Hayır | Aylık istatistikler |
| completed_marathons | Array | Hayır | Tamamlanan maratonlar |
| generated_at | DateTime | Evet | Özet oluşturulma tarihi |

Her kullanıcı ve yıl için tek bir güncel özet oluşturulacaktır.

## 34. Öneri Sistemi (recommendations)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| user_id | ObjectId | Evet | Kullanıcı kimliği |
| movie_id | ObjectId | Evet | Önerilen film |
| recommendation_type | Enum | Evet | Öneri yöntemi |
| recommendation_score | Double | Hayır | Öneri skoru |
| reason | String | Hayır | Önerilme gerekçesi |
| model_version | String | Hayır | Model sürümü |
| generated_at | DateTime | Evet | Öneri oluşturulma tarihi |
| expires_at | DateTime | Hayır | Geçerlilik süresi |

### Öneri Türleri

- content_based
- collaborative_filtering
- hybrid
- popularity_based

### Kullanılabilecek Özellikler

- Film türleri
- Film anahtar kelimeleri
- Film açıklamaları
- Oyuncu ve yönetmen ilişkileri
- Kullanıcı puanları
- Kullanıcı favorileri
- İzleme geçmişi
- Kullanıcının film tercihleri

Model girdileri yalnızca kullanımına izin verilen verilerden
oluşturulacaktır.

## 35. Yapay Zekâ Destekli Film Arama

| Alan | Tip | Açıklama |
|---|---|---|
| query_text | String | Kullanıcının arama ifadesi |
| detected_genres | Array | Belirlenen film türleri |
| detected_keywords | Array | Belirlenen temalar |
| year_range | Object | Film yılı aralığı |
| detected_people | Array | Belirlenen kişi isimleri |
| search_filters | Object | Arama filtreleri |
| matched_movie_ids | Array | Eşleşen filmler |
| relevance_scores | Array | İlgililik skorları |
| model_version | String | Kullanılan model sürümü |

### Semantik Arama Verileri

| Alan | Tip | Açıklama |
|---|---|---|
| movie_id | ObjectId | İlgili film |
| embedding | Array | Sayısal metin temsili |
| embedding_model | String | Kullanılan model |
| embedding_dimension | Integer | Vektör boyutu |
| source_fields | Array | Vektör oluşturmada kullanılan alanlar |
| generated_at | DateTime | Oluşturulma tarihi |

Semantik arama için yalnızca lisansı uygun metin ve veri alanları
kullanılacaktır.

Spotify içerikleri yapay zekâ modeli girdilerine dahil edilmeyecektir.

Kullanıcı arama ifadelerinin kalıcı olarak saklanması zorunlu değildir.

## 36. Mini Oyunlar (games)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | Oyun kimliği |
| title | String | Evet | Oyun adı |
| description | String | Hayır | Oyun açıklaması |
| game_type | Enum | Evet | Oyun türü |
| difficulty | Enum | Evet | Zorluk seviyesi |
| is_active | Boolean | Evet | Aktiflik durumu |

### Oyun Türleri

- movie_trivia
- guess_the_movie
- guess_the_actor
- guess_the_director
- guess_the_poster
- guess_the_release_year
- higher_or_lower

### Oyun Soruları (game_questions)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | Soru kimliği |
| game_id | ObjectId | Evet | Oyun kimliği |
| question_text | String | Evet | Soru metni |
| options | Array | Hayır | Cevap seçenekleri |
| correct_answer | String | Evet | Doğru cevap |
| movie_id | ObjectId | Hayır | İlgili film |
| person_id | ObjectId | Hayır | İlgili kişi |
| image_url | String | Hayır | Soru görseli |
| difficulty | Enum | Evet | Zorluk |
| explanation | String | Hayır | Cevap açıklaması |

Doğru cevap alanı, kullanıcı soruyu cevaplamadan önce
frontend tarafına gönderilmeyecektir.

### Oyun Sonuçları (game_results)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| user_id | ObjectId | Evet | Kullanıcı kimliği |
| game_id | ObjectId | Evet | Oyun kimliği |
| score | Integer | Evet | Oyun skoru |
| correct_count | Integer | Evet | Doğru cevap sayısı |
| incorrect_count | Integer | Evet | Yanlış cevap sayısı |
| total_questions | Integer | Evet | Soru sayısı |
| duration_seconds | Integer | Hayır | Oyun süresi |
| played_at | DateTime | Evet | Oynanma tarihi |

## 37. Veri Kaynakları (data_sources)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | Kaynak kimliği |
| name | String | Evet | Veri kaynağı adı |
| source_type | Enum | Evet | Kaynak türü |
| base_url | String | Hayır | Temel erişim adresi |
| documentation_url | String | Hayır | Dokümantasyon adresi |
| license_url | String | Hayır | Lisans adresi |
| authentication_type | String | Hayır | Kimlik doğrulama türü |
| storage_policy | Enum | Evet | Depolama politikası |
| attribution_required | Boolean | Hayır | Kaynak gösterme zorunluluğu |
| rate_limit | Object | Hayır | İstek sınırı bilgileri |
| status | Enum | Evet | Kaynak durumu |
| last_success_at | DateTime | Hayır | Son başarılı erişim |
| last_error_at | DateTime | Hayır | Son hata tarihi |
| last_error_message | String | Hayır | Son hata açıklaması |

### Kaynak Türleri

- rest_api
- dataset
- sparql
- manual_reference

### Depolama Politikaları

- persistent_allowed
- temporary_cache_only
- live_only
- pending_license_review
- reference_only

### Kaynak Durumları

- active
- inactive
- pending
- error

API anahtarları, Client Secret ve erişim jetonları
data_sources koleksiyonunda saklanmayacaktır.

## 38. Veri Kökeni Bilgileri (data_provenance)

Verilerin hangi kaynaktan, ne zaman ve hangi kayıt üzerinden
elde edildiğini tanımlar.

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| entity_id | ObjectId | Evet | İlgili belge |
| entity_type | String | Evet | Film, kitap, kişi vb. |
| source_name | String | Evet | Kaynak adı |
| source_record_id | String | Hayır | Kaynaktaki kayıt kimliği |
| source_fields | Array | Hayır | Kaynaktan alınan alanlar |
| source_reference | String | Hayır | Kaynak bağlantısı |
| fetched_at | DateTime | Evet | Veri çekme tarihi |
| transformation_version | String | Hayır | Dönüştürme sürümü |
| verification_status | Enum | Hayır | Doğrulama durumu |

## 39. ETL İşlem Kayıtları (etl_logs)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | İşlem kaydı |
| run_id | String | Evet | ETL çalışma kimliği |
| pipeline_name | String | Evet | ETL sürecinin adı |
| source_name | String | Evet | Veri kaynağı |
| stage | Enum | Evet | ETL aşaması |
| status | Enum | Evet | İşlem durumu |
| started_at | DateTime | Evet | Başlangıç zamanı |
| finished_at | DateTime | Hayır | Bitiş zamanı |
| duration_ms | Long | Hayır | İşlem süresi |
| extracted_count | Integer | Hayır | Çekilen kayıt sayısı |
| transformed_count | Integer | Hayır | İşlenen kayıt sayısı |
| inserted_count | Integer | Hayır | Eklenen kayıt sayısı |
| updated_count | Integer | Hayır | Güncellenen kayıt sayısı |
| skipped_count | Integer | Hayır | Atlanan kayıt sayısı |
| failed_count | Integer | Hayır | Başarısız kayıt sayısı |
| retry_count | Integer | Hayır | Yeniden deneme sayısı |
| error_code | String | Hayır | Hata kodu |
| error_message | String | Hayır | Hata açıklaması |

### ETL Aşamaları

- extract
- transform
- load

### İşlem Durumları

- pending
- running
- success
- partial_success
- failed
- cancelled

Gizli API bilgileri ve kullanıcı parolaları log kayıtlarına
dahil edilmeyecektir.

## 40. Veri Kalitesi Kayıtları (data_quality_logs)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | Kalite kaydı |
| run_id | String | Hayır | İlgili ETL çalışması |
| entity_type | String | Evet | Veri kategorisi |
| entity_id | ObjectId | Hayır | İlgili belge |
| source_name | String | Evet | Veri kaynağı |
| source_record_id | String | Hayır | Kaynak kayıt kimliği |
| field_name | String | Hayır | Sorunlu alan |
| issue_type | Enum | Evet | Sorun türü |
| severity | Enum | Evet | Sorun önem seviyesi |
| description | String | Hayır | Sorun açıklaması |
| resolution_status | Enum | Evet | Çözüm durumu |
| detected_at | DateTime | Evet | Tespit tarihi |
| resolved_at | DateTime | Hayır | Çözülme tarihi |

### Veri Kalitesi Sorunları

- missing_value
- duplicate_record
- invalid_format
- invalid_value
- conflicting_sources
- unmatched_record
- incorrect_relation
- outdated_data
- api_error
- license_restriction

### Önem Seviyeleri

- info
- warning
- error
- critical

### Çözüm Durumları

- pending
- resolved
- ignored
- manual_review

## 41. Yönetici İşlem Kayıtları (audit_logs)

| Alan | Tip | Zorunlu | Açıklama |
|---|---|---|---|
| _id | ObjectId | Evet | İşlem kimliği |
| admin_id | ObjectId | Evet | İşlemi yapan yönetici |
| action | String | Evet | Gerçekleştirilen işlem |
| entity_type | String | Hayır | Etkilenen veri türü |
| entity_id | ObjectId | Hayır | Etkilenen belge |
| description | String | Hayır | İşlem açıklaması |
| status | Enum | Evet | İşlem durumu |
| created_at | DateTime | Evet | İşlem tarihi |

## 42. Benzersizlik Kuralları

Aşağıdaki alanlar veya alan kombinasyonları için benzersizlik
kontrolleri uygulanacaktır.

| Veri Grubu | Benzersiz Alan veya Kombinasyon |
|---|---|
| movies | tmdb_id |
| people | tmdb_id, mevcutsa imdb_id |
| genres | tmdb_id |
| keywords | tmdb_id |
| companies | tmdb_id |
| movie_collections | tmdb_id |
| books | open_library_id, mevcutsa wikidata_id |
| book_editions | Kaynağa özgü baskı kimliği |
| authors | open_library_id |
| soundtracks | musicbrainz_release_id |
| tracks | soundtrack_id + disc_number + track_number |
| watch_providers | provider_id |
| movie_availability | movie_id + provider_id + region + access_type |
| users | username ve email |
| favorites | user_id + movie_id |
| watchlist_items | watchlist_id + movie_id |
| reviews | user_id + movie_id |
| marathon_items | marathon_id + version + movie_id |
| marathon_progress | user_id + marathon_id + marathon_version |
| yearly_summaries | user_id + year |

Opsiyonel harici kimlikler için null değerlerin benzersizlik
çakışmasına neden olmaması sağlanacaktır.

Farklı kaynak kimlikleri aynı kayıt üzerinde bulunabilir.
Aynı isim tek başına benzersizlik kriteri olmayacaktır.

## 43. Veri Doğrulama Kuralları

- Film adı boş olamaz.
- Kullanıcı adı ve e-posta boş olamaz.
- Film süresi negatif olamaz.
- Müzik süresi negatif olamaz.
- Bütçe ve gişe değerleri negatif olamaz.
- Oy sayıları negatif olamaz.
- Film puanları ilgili kaynağın geçerli puan aralığında olmalıdır.
- Kullanıcı puanları 1–10 arasında olmalıdır.
- Maraton ilerleme yüzdesi 0–100 arasında olmalıdır.
- Eşleştirme güven skoru 0–1 arasında olmalıdır.
- ISBN değerleri biçim ve kontrol basamağı açısından doğrulanmalıdır.
- Film-kitap ilişkileri doğrulanabilir bir kaynağa dayanmalıdır.
- Film-müzik eşleştirmelerinde yalnızca isim benzerliği kullanılmamalıdır.
- Harici kimlikler kaynaklarına uygun biçimde doğrulanmalıdır.
- Tarih alanları geçerli tarih bilgileri içermelidir.
- Kaynak güncelleme tarihleri korunmalıdır.
- Birbirine bağlı kayıtların referans bütünlüğü kontrol edilmelidir.

## 44. Veri Güncelleme Stratejisi

Aşağıdaki süreler başlangıç için önerilen hedef aralıklardır.
API kotaları, lisans koşulları ve performans testleri sonucunda
değiştirilebilecektir.

| Veri Türü | Önerilen Güncelleme Sıklığı |
|---|---|
| Yeni çıkan filmler | Günlük |
| Popüler filmler | Günlük |
| Trend filmler | Günlük |
| IMDb puanları | Günlük |
| TMDb puanları | Günlük veya haftalık |
| Dijital yayın platformları | Günlük veya haftalık |
| Film detayları | Haftalık veya ihtiyaç halinde |
| Oyuncu ve yönetmen profilleri | Aylık veya ihtiyaç halinde |
| Kitap verileri | Aylık veya ihtiyaç halinde |
| Film-kitap ilişkileri | Aylık veya ihtiyaç halinde |
| Ödüller ve adaylıklar | Haftalık veya dönemsel |
| Spotify verileri | Canlı veya izinli önbellekleme |
| MusicBrainz verileri | Erişim ve lisans koşullarına göre |
| Kullanıcı istatistikleri | İhtiyaç halinde |
| Yıllık sinema özeti | Yıllık veya kullanıcı isteğiyle |
| Maraton ilerlemeleri | Kullanıcı işlemi sonrasında |

## 45. Veri Kaynakları Test Durumu

| Kaynak | Test Durumu |
|---|---|
| TMDb | Başarılı |
| TMDb Watch Providers | Başarılı |
| Open Library | Başarılı |
| Google Books | Başarılı |
| Spotify | Başarılı |
| Wikidata | Başarılı |
| IMDb veri setleri | ETL aşamasında doğrulanacak |
| MusicBrainz | Tekrar test edilecek |
| Box Office Mojo | Manuel referans |

MusicBrainz için planlanan veri alanları henüz canlı API yanıtıyla
doğrulanmamıştır.

Henüz test edilmeyen diğer endpoint ve veri alanları geliştirme
aşamasında ayrıca doğrulanacaktır.

## 46. Sonuç

Bu veri sözlüğü CineNexus'un mevcut ve planlanan özellikleri için
mantıksal veri yapısını tanımlamaktadır.

Belgede tanımlanan her veri grubu bağımsız bir MongoDB koleksiyonu
olmak zorunda değildir.

MongoDB veri modeli tasarlanırken aşağıdaki yöntemler
değerlendirilecektir:

- Embedded Documents
- Document References
- Indexing
- Unique Indexes
- Schema Validation
- Aggregation Pipelines

Hesaplanan verilerin hangilerinin kalıcı olarak saklanacağı,
hangilerinin ihtiyaç halinde üretileceği performans analizleri
sonucunda belirlenecektir.

Veri kaynaklarından gelen alanların hedef veri modeline nasıl
dönüştürüleceği data_mapping.md belgesinde tanımlanacaktır.