# CineNexus Google Books entegrasyonu

15 Aralık 2026 · Aşama 3.8

Google Books, CineNexus’a ikinci bir bibliyografik kaynak sağlar. Veri birimi Volume, kitap veya dergi kaydıdır. Open Library Work, Edition ve Author kimlikleriyle bire bir eşleme yapılmaz. Bir ISBN birden çok Volume’da bulunabilir. Farklı baskılar, diller ve aynı adlı kitaplar bağımsız kalır. Yazarlar kaynak sırasındaki adlarıyla korunur. Kimlik veya ilk yayın yılı türetilmez.

## Kullanım

```python
from etl.clients.google_books_client import GoogleBooksClient
from etl.extract.google_books_extractor import GoogleBooksExtractor

with GoogleBooksClient(max_http_attempts=10) as client:
    with GoogleBooksExtractor(client) as books:
        search = books.extract_book_candidates(
            title="Dune", author="Frank Herbert", max_results=5
        )
        batch = books.extract_books_by_isbns(["0143111582", "9780143111580"])
        for candidate in search["data"]["candidates"]:
            detail = books.extract_volume(candidate["source_id"], profile="full")
```

Her istemci bir çalışma bütçesini temsil eder. Aynı istemciye bağlı extractor çağrıları ve tekil sorgular bu bütçeyi paylaşır. Extractor kendi oluşturduğu istemciyi kapatır. Enjekte edilen istemci ve HTTP oturumu sahiplerinde kalır. İçe aktarma ve nesne oluşturma ağ, veri dosyası veya MongoDB erişimi gerektirmez.

## İstemci ve sorgular

[Books v1 rehberi](https://developers.google.com/books/docs/v1/using) ve [API ana sayfası](https://developers.google.com/books) temel alınmıştır. İstemci yalnızca herkese açık GET istekleri gönderir.

| Metot | Yol ve davranış |
|---|---|
| [search_volumes](https://developers.google.com/books/docs/v1/reference/volumes/list) | `/volumes` üzerinden tek sayfa |
| search_by_isbn | Aynı yol, `q=isbn:…` ve sırayla `isbn_matches` |
| [get_volume](https://developers.google.com/books/docs/v1/reference/volumes/get) | `/volumes/{volume_id}` üzerinden kimliği denetlenen detay |
| iter_volumes | Aynı liste yolunda sınırlı sayfalama ve Volume ID tekrar kontrolü |

`build_query` serbest `query` metninin sonuna title → intitle, author → inauthor, publisher → inpublisher, subject → subject ve isbn → isbn terimlerini ekler. Çok sözcüklü yapılandırılmış değerler tırnak içine alınır. İç çift tırnaklar boşluk olarak ele alınır. Özel sözdizimi, lccn ve oclc için ham sorgu kullanılabilir. ISBN doğrulaması için yapılandırılmış isbn alanını kullanın. Ham arama operatörleri bağımsız olarak ayrıştırılmaz. Boş ve kontrol karakterli girişler reddedilir. Birleşik sorgu için yerel sınır 1024 karakterdir. Unicode kodlamasını Requests yapar.

| Python | API | Kapsam |
|---|---|---|
| start_index | startIndex | Sıfır tabanlı başlangıç |
| max_results | maxResults | Tek sayfada 1–40. Referansta 0 da geçerli. CineNexus ilerleme için pozitif değer ister. |
| language | langRestrict | İki küçük ASCII harfi. Dil kayıt listesi kontrol edilmez. None filtresiz, default ise DEFAULT_LANGUAGE içindeki ana dil. |
| order_by | orderBy | relevance, newest |
| print_type | printType | books, magazines, all |
| access_filter | filter | partial, full, free-ebooks, paid-ebooks, ebooks |
| download | download | epub filtresi dosya indirmez |
| projection | projection | full, lite |
| fields | fields | Üst düzey alan adları dizisi. id, aramada ayrıca totalItems ve items korunur. |

[Alan seçimi](https://developers.google.com/books/docs/v1/performance) isteğe bağlıdır. ISBN karşılaştırmasında volumeInfo gereklidir. Varsayılan sorgu alanları daraltmaz. Güvenli yerel Volume ID sözdizimi 1–128 ASCII harf, rakam, alt çizgi veya kısa çizgidir. Bu politika olası tüm Google kimlik biçimlerini kapsama garantisi vermez. Büyük küçük harf ve baştaki sıfırlar korunur.

Sayfalama dönen öğe sayısı kadar ilerler. Boş ya da kısa sayfa, toplamın sonu, yeni kimlik üretilmemesi ve sayfa, kayıt veya deneme sınırı döngüyü durdurur. totalItems değişebilir. Sıfır sonuçta items eksik olabilir. Sayfa içinde bozuk adaylar konumlarıyla bildirilir. İstemci tek sayfalık ham liste verirken extractor kimlik kontrolü ve tekilleştirme uygular.

## Güvenlik ve bütçe

Config içindeki GOOGLE_BOOKS_BASE_URL değeri yalnızca `https://www.googleapis.com/books/v1` olabilir. GOOGLE_BOOKS_API_KEY mevcut ortamdan okunur. Eksik anahtar ConfigurationError üretir. Anahtar BaseClient params üzerinden key olarak iletilir. Yönlendirme, OAuth, kişisel kitaplık, başka hizmet kimlik bilgileri ve ek adaptör retry işlemleri kullanılmaz. Enjekte edilen oturum güvenilir olmalı ve özel kayıt yapan hook içermemelidir. Ham HTTP trafiği kaydı açılmamalıdır. İstemci tam istek URL’sini raporlamaz. Uygulama loglarında yalnızca deneme, sonuç sayısı, güvenli hata ve kalite kodları kullanılır. Merkezi log rotasyonu korunur.

BaseClient zaman aşımı, TLS, RateLimiter ve RetryPolicy sağlar. REQUEST_TIMEOUT, MAX_RETRIES, RETRY_DELAY, MAX_RETRY_DELAY ve RETRY_JITTER merkezi ayarlardır. Süreç içindeki varsayılan istemciler hız sınırlayıcıyı paylaşır. Her tekrar denemesi de bütçe ve hız sınırına tabidir. Geçici bağlantı hataları, 408, 429 ve 500/502/503/504 için mevcut üstel bekleme, jitter ve Retry-After uygulanır. Aşırı bekleme gerektiren istek ertelenir. TLS hataları tekrar edilmez.

[Google API hata modeli](https://cloud.google.com/apis/docs/errors) bağlamında error.errors ve error.details içindeki bilinen reason değerleri izin listesiyle sınıflanır. keyInvalid, accessNotConfigured, anahtar kısıtları, dailyLimitExceeded ve quotaExceeded çalışmayı durdurur. Genel kota hatasından gün veya sıfırlama saati çıkarılmaz. 401 ve 403 yeniden denenmez. 429 geçici hız hatası tekrarları tükenince işlem durur. 400 geçersiz istek ve 404 bulunamayan kayıt ayrı kalır. Books için tüm reason değerlerinin eksiksiz listesi ve projenin Cloud kotası doğrulanamadı. Canlı test sırasında hata oluşmadığı için bu ayrımlar sentetik örneklerle sınandı.

| GOOGLE_BOOKS_ sonrasındaki ad | Yerel varsayılan |
|---|---|
| REQUESTS_PER_SECOND | 2 |
| SEARCH_LIMIT | 20 |
| MAX_PAGES | 5 |
| DEFAULT_EXTRACTION_PROFILE | standard |
| DEFAULT_PRINT_TYPE | books |
| DEFAULT_ORDER_BY | relevance |
| MAX_ISBN_CANDIDATES | 5 |
| MAX_HTTP_ATTEMPTS_PER_RUN | 100 |
| LIVE_TEST_ENABLED | false |
| LIVE_TEST_MAX_REQUESTS | 15 |

## Extractor ve kaynak zarfı

`extract_volume` tek GET gerçekleştirir. `extract_book_candidates` arama sırasını, sorguyu, filtreleri, kaynak dilini, adayları ve istenen limiti tutar. `extract_by_isbn` özgün ve normalleştirilmiş ISBN, tür, checksum doğrulaması ve aday başına karşılaştırma ekler. `extract_volumes` ve `extract_books_by_isbns` sıralı çalışır. Azami 1000 girdi sınırı geçersiz ya da sonsuz akışları da sınırlar. Çalışma içi tekrar kontrolü toplu çağrıdaki kimlikleri ve girdi konumlarını tutar. Ayrı çağrılar arasında yanıt önbelleği bulunmaz. Eşdeğer ISBN girdisi ilk sorguya referans verir. Farklı sorgulardaki aynı Volume her sorguyla ilişkisini korur.

| Profil | data.volume kapsamı |
|---|---|
| basic | Kimlik, başlık, alt başlık, yazarlar, industryIdentifiers ve yayın tarihi |
| standard | volumeInfo, searchInfo, kind, etag, selfLink ve kimlik |
| full | Güvenlik süzgecinden geçen tüm kaynak alanları, satış ve erişim dahil |
| custom | categories ile seçilen üst düzey alanlar ve kimlik. Örneğin `categories=("volumeInfo", "saleInfo")` |

Profiller çıktıyı belirler. Kalite incelemesi seçimden önce gelen kaynak üzerinde yapılır. Kimlik ve sürüm bilgileri zarf düzeyinde de bulunabilir. source, entity_type, source_id, fetched_at (UTC), extraction_profile, endpoint_category, status, data, quality_issues, errors ve truncated birlikte yorumlanır. Aramada kaynak kimliği boş, adayın kimliği Volume ID’dir. Başarılı boş liste normaldir. İsteğe bağlı eksikler kalite bulgusudur. Geçerli kayıtlarla birlikte hatalar varsa partial_success, yalnızca hata varsa failed döner. Sınır nedeniyle kesilen aramada truncated ayrıca incelenir. Geçersiz çağrı parametreleri istek öncesi hata üretir.

Toplu sonuç records ve summary bölümlerinden oluşur. Özet UTC başlangıç ve bitişi, monoton süreyi, run_id, kayıt durumlarını, tekrarları, geçersiz ISBN’leri, bulunan ve benzersiz Volume sayılarını, ISBN eşleşmelerini ve durma nedenini taşır. search_calls ve detail_calls mantıksal çağrılardır. isbn_calls aramaların alt kümesidir. http_attempts gerçek denemeleri, retry_count tekrarları, http_success ve http_failed alınan yanıtları, transport_errors yanıtsız hataları sayar.

## Veri kalitesi ve erişim

[Volume alanlarının resmi tanımı](https://developers.google.com/books/docs/v1/reference/volumes) kaynak biçimini açıklar.

- industryIdentifiers içindeki ISBN_10 ve ISBN_13, isbn_utils ile checksum kontrolünden geçer. ISSN ve OTHER kaynakta kalır. Yardımcı listede tekrarlar ayıklanır. exact, equivalent, different ve missing sonuçları adayın ilk sırada olmasından bağımsızdır.
- publishedDate baskı tarihidir. year, month, day, missing, unexpected ve invalid hassasiyetleri ayrılır. Eksik gün ve ay doldurulmaz. pageCount sıfır, negatif, eksik veya yanlış türdeyse işaretlenir. data_sources.md içindeki ileride null yapma kararı bu aşamada uygulanmaz. averageRating 1–5, ratingsCount negatif olmayan tam sayı olarak kontrol edilir.
- Yazar ve kategori dizileri, eksik başlık ve dil kontrol edilir. language_mismatch istenen ve dönen dil farklıysa verilir. description ve searchInfo.textSnippet HTML içerebilir. Parçacık tam açıklama değildir. Görüntüleme öncesi güvenli işleme gerekir.
- imageLinks, previewLink, infoLink, canonicalVolumeLink, buyLink ve webReaderLink kaynak referanslarıdır. Ham alanlar doğrudan tıklanabilir içerik olarak kullanılmamalıdır. safe_link yalnızca sınırlı bir HTTPS host listesine izin verir. get_available_image_links ve select_cover_image güvenli boyutları seçer. HTTP adresi dönüştürülmez. Başka ülke alan adları elenebilir. Takip parametreleri için yeni adres üretilmez. Kimlik bilgisi taşıyan bağlantılar süzülür. İndirme ve ACS token alanları çıkarılır.
- saleInfo ülke, isEbook, offers, listPrice ve retailPrice alanlarını korur. FOR_SALE, FREE, NOT_FOR_SALE ve FOR_PREORDER ayrı kalır. Eksik fiyat ücretsiz anlamına gelmez. Negatif tutar ve üç büyük harfe uymayan para kodu işaretlenir. Para biriminin geçerliliği dış bir sicilden kontrol edilmez.
- accessInfo ülke, viewability, accessViewStatus, publicDomain, embeddable, textToSpeechPermission, quoteSharingAllowed ile epub ve pdf kullanılabilirliğini korur. Önizleme tam erişim garantisi vermez. Ülke kullanıcı konumunu kanıtlamaz. Fiyat ve erişim bölge ve zamana göre değişebilir.

## Saklama ve yayın

[Google API koşulları](https://developers.google.com/terms) kapsamındaki kalıcı kopya, veri tabanı, yeniden dağıtım ve önbellek süresi kısıtları dikkate alınmalıdır. İzin veya geçerli istisna doğrulanmadan içerik arşivlenmez. Önbellek başlığıyla izin verilen süre aşılmamalıdır. Canlı veriler yalnızca işlem belleğindedir. RawJSONStore atomik UTF-8 yazma ve üzerine yazma koruması sentetik verilerle geçici dizinde sınanır. Canlı kayıtlar için dışa aktarma açılmamıştır.

[Books ek şartları](https://developers.google.com/books/terms) uygulamadan ücret almak için ayrı anlaşma veya yazılı izin, hak sahipleri için iletişim ve gerektiğinde içerik kaldırma yükümlülüklerini belirtir. [Marka ve atıf kuralları](https://developers.google.com/books/branding) sonuçlar ve önizlemeler gösterilirken Google atfı, uygun marka öğeleri ve bağlantı ister. Açıklama, bibliyografik bilgi, fiyat ve kapak için ortak bir yeniden yayın izni doğrulanmadı. publicDomain alanı tüm ülkelerde sınırsız izin sağlamaz. Yayın öncesi haklar ayrıca değerlendirilmelidir. Bu aşamada içerik indirme, arayüz, kaynaklar arası eşleştirme, normalizasyon ve MongoDB yüklemesi yoktur.

## Doğrulama

Belgelerin erişim tarihi 15 Aralık 2026. Çevrimdışı testler sentetik Requests adaptörü, sahte anahtar ve beklemesiz retry politikası kullanır. Normal koşu `.\venv\Scripts\python.exe -m pytest tests/ -v` şeklindedir. Canlı doğrulama için proje kökünde çalıştırılan PowerShell komutu aşağıdadır.

```powershell
$env:GOOGLE_BOOKS_LIVE_TEST_ENABLED='true'
try {
    .\venv\Scripts\python.exe -m pytest tests/integration/test_google_books_live.py -m google_books_live -q -s --tb=no
} finally {
    Remove-Item Env:GOOGLE_BOOKS_LIVE_TEST_ENABLED
}
```

Bir yetkilendirilmiş doğrulama için süreçler dahil toplam 15 deneme sınırı uygulanır. Komut yeni bir istemci oluşturur. Yeniden koşu öncesi kullanılan denemeleri çıkarıp yalnızca kalan sayıyı süreç ortamındaki GOOGLE_BOOKS_LIVE_TEST_MAX_REQUESTS ile sınırlamak gerekir. Bu doğrulamada tek süreçte yedi GET kullanıldı. İlk Dune sayfası sayfalama için tekrar kullanıldı. Detay ve zarf aynı gerçek istekte doğrulandı. ISBN araması ve detay arasında sayfa sayısı farkı ve Türkçe filtresine rağmen başka diller gözlendi. Kaynak değeri değiştirilmez.

