# CineNexus Open Library entegrasyonu

Open Library, CineNexus’un kitap uyarlamaları özelliği için eser, baskı ve yazar kayıtları sağlar. Aşama 3.7 bibliyografik veriyi toplar, kaynak biçimini korur ve sonraki ETL adımlarına izlenebilir zarflar sunar. Film-kitap ilişkileri, kaynaklar arası eşleştirme, ortak veri modeli ve MongoDB aktarımı sonraki aşamaların kapsamındadır.

| Kaynak kaydı | Kimlik ve içerik |
| --- | --- |
| Work | OL…W ile tanımlanan eser. Başlık, açıklama, konular, yazar ve kapak referansları ile varsa ilk yayın tarihi içerir. |
| Edition | OL…M ile tanımlanan baskı. ISBN, baskı tarihi, yayınevi, dil, sayfa sayısı ve fiziksel biçim gibi bilgiler içerir. Birden çok Work referansı taşıyabilir. |
| Author | OL…A ile tanımlanan yazar kaydı. Ad, alternatif adlar, biyografi, doğum ve ölüm tarihi, fotoğraf ve harici kimlikler bulunabilir. Aynı ada sahip kişiler farklı kaynak kimlikleriyle korunur. |

Açıklama, biyografi ve ilk cümle gibi alanlar metin veya iç içe metin nesnesi olabilir. Ham alanlar her iki durumda da korunur. Yardımcılar temiz bir okuma sunar ve kayıtta bulunmayan değerler eksik kalır.

## HTTP istemcisi

OpenLibraryClient ortak BaseClient üzerinden Requests oturumunu, TLS doğrulamasını, zaman aşımını, JSON ayrıştırmasını, güvenli loglamayı ve API hata sınıflarını kullanır. Yapılandırılmış API kökü varsayılan olarak https://openlibrary.org, görsel kökü https://covers.openlibrary.org adresidir. İstemci oluşturulurken ağ veya dosya erişimi yapılmaz. Açık okuma endpoint’leri için API anahtarı gerekmez. Hazırlanan isteklerden oturum kimlik bilgileri ve çerezleri çıkarılır. Dışarıdan verilen HTTP oturumunu ve istemciyi kendi sahipleri kapatır.

CineNexus/1.0 varsayılan User-Agent değeridir. Open Library, sık kullanım yapan uygulamalardan uygulama adıyla birlikte ulaşılabilir bir e-posta ya da telefon bilgisi ister. Open Library, iletişim bilgisi olmayan istekler için saniyede 1, tanımlanmış istemciler için saniyede 3 istek belgeler. CineNexus için yayınlanmış proje iletişim bilgisi doğrulanana kadar yerel tavan saniyede 1 istektir. Kullanım yayına alınırken gerçek proje iletişim bilgisini User-Agent’a ekleme ve kullanım senaryosunu kaydetme işi açıktır. [API kullanımı ve istek sınırları](https://openlibrary.org/developers/api)

Varsayılan istemciler süreç içinde Open Library hız sınırlayıcısını paylaşır. İlk deneme hemen başlayabilir. Retry ve ISBN yönlendirmesiyle gönderilen ek istekler de hız ve deneme bütçesine tabidir. BaseClient geçici hatalarda exponential backoff, jitter ve Retry-After politikasını uygular. 404 yeniden denenmez. Retry-After azami beklemeyi aştığında işlem ertelenir. Requests adaptöründeki bağımsız retry kabul edilmez. Ortak BaseClient yönlendirme ve TLS davranışları korunur.

## Endpoint’ler

Bütün aşağıdaki metotlar GET kullanır. Doğrulanmamış, çok büyük veya yanlış türdeki girdiler ağ çağrısından önce reddedilir.

| Metot | Endpoint | Parametre ve sonuç |
| --- | --- | --- |
| search_books | /search.json | q, title, author, isbn, subject, lang, fields ve page/limit. Ham Work adayları. |
| get_work | /works/{work_id}.json | Work kimliği. Ham eser. |
| get_work_editions | /works/{work_id}/editions.json | Work kimliği ve offset/limit. Ham baskı sayfası. |
| get_edition | /books/{edition_id}.json | Edition kimliği. Ham baskı. |
| get_author | /authors/{author_id}.json | Author kimliği. Ham yazar. |
| get_author_works | /authors/{author_id}/works.json | Author kimliği ve offset/limit. Ham eser sayfası. |
| search_authors | /search/authors.json | q ve page/limit. Ham yazar adayları. |
| get_book_by_isbn | /isbn/{isbn}.json | Checksum’ı geçerli ISBN. Ham Edition. |
| get_books_by_bibkeys | /api/books | En fazla 20 ISBN, Edition OLID, OCLC veya LCCN. format=json ve jscmd=viewapi veya data. Eşleşen anahtarlar için sözlük. |

Kitap araması Unicode başlık ve yazar adlarını, başlık-yazar birleşimini, ISBN ve konuyu Requests parametre kodlamasıyla gönderir. Arama alanları doğrulanmış bir listeyle sınırlanır ve kimlik denetimi için key eklenir. fields=* kullanılmaz. Kaynak numFound, num_found, numFoundExact ve start biçimlerine rastlanabilir. Ham tek sayfalık metotlar yanlış varlık kimliği gördüğünde yapı hatası verir. Sayfa iterator’ları geçersiz kimlikleri sayar ve aynı sayfadaki geçerli kayıtları işleyebilir. İç içe editions alanı seçildiğinde Edition kayıtları Work kimliğine göre tekilleştirilmez. [Search API](https://openlibrary.org/dev/docs/api/search) · [Güncel arama uygulaması](https://github.com/internetarchive/openlibrary/blob/master/openlibrary/fastapi/search.py) · [Arama alanları](https://github.com/internetarchive/openlibrary/blob/b4afa14b0981ae1785c26c71908af99b879fa975/openlibrary/plugins/worksearch/schemes/works.py)

Work ve Edition endpoint’leri bibliyografik verinin farklı seviyelerini döndürür. Edition kaydındaki works ilişkileri, yoksa boş bir ilişki listesi olarak gösterilebilir. Eksik ilişkiler başlıktan kurulmaz. Work’ün ilk yayın yılı, Edition’ın ham baskı tarihinden ayrı kalır. Kaynaktaki yıl, ay, gün ve serbest metin biçimleri korunur. Mesela 1965 yılına ay veya gün eklenmez. Sayfa sayısı veya tarih belirsizse ham alanla birlikte kalite sinyali tutulur. series, series_name veya series_position kaynakta varsa korunur. Önceki data_sources.md seri alanlarını temel alanlar arasında listeliyor. Güncel arama alan listesinde series_name ve series_position doğrulanmadığı için bu ikisi istemcinin fields seçiminde sunulmaz. Konular kitap metaverisi olarak kalır. [Books API](https://openlibrary.org/dev/docs/api/books) · [Authors API](https://openlibrary.org/dev/docs/api/authors)

Aramada language="tr-TR" yapılandırması lang=tr biçiminde bir sıralama tercihi gönderir. edition_language="tur" ise q sorgusuna belgelenen language:tur kısıtını ekler. Baskıların eng, tur, fre ve ger gibi kaynak kodları ve /languages/… yolları ham cevapta korunur. filter_editions_by_language() toplanmış baskılar içinde kaynak koduna göre kesin filtre uygular. [Search API dil parametreleri](https://openlibrary.org/dev/docs/api/search) · [Library of Congress MARC dil kodları](https://www.loc.gov/marc/languages/)

## ISBN, kapak ve erişim

ISBN-10 ve ISBN-13, baştaki sıfırları koruyan dizelerdir. Boşluk ve tireler sorgu kopyasından kaldırılır. ISBN-10 son basamağındaki X ve iki biçimin checksum’ı doğrulanır. Geçerli ISBN-10’dan 978 önekli ISBN-13 türetilebilir. 979 ISBN’leri için ISBN-10 üretilmez. Kaynakta geçersiz veya yinelenen ISBN varsa kayıt değiştirilmeden kalite sayacına işlenir. Biçimsel geçerlilik katalog eşleşmesine dair kanıt sunmaz.

ISBN endpoint’i bir baskı hedefi döndürürse istemci en fazla bir yönlendirme uygular. Hedef aynı HTTPS kaynağında geçerli /books/OL…M yolu olmalıdır. Hedef doğrulandıktan sonra istemci JSON yolunu kendi oluşturur. Harici konum, sorgu, fragment, kodlanmış yol, yanlış kimlik ve ikinci yönlendirme reddedilir. Eski bibkeys arayüzü uyumluluk amaçlıdır. Bibkeys verisi Edition detay çağrısıyla aynı kapsamda değildir ve bulunamayan anahtarlar sözlükte yer almayabilir. [Books API ISBN ve legacy bibkeys](https://openlibrary.org/dev/docs/api/books) · [ISBN yönlendirmesinin kaynak kodu](https://github.com/internetarchive/openlibrary/blob/master/openlibrary/plugins/openlibrary/code.py)

build_cover_url, build_isbn_cover_url ve build_olid_cover_url kapak, build_author_photo_url yazar fotoğrafı adresi oluşturur. Boyutlar S, M ve L’dir. Alınmış görsel kimliği yoksa kimlik tabanlı yardımcı None döndürür. Başarılı URL oluşturma, dosyanın varlığını doğrulamaz. Kapak URL’lerindeki default=false parametresi, görsel yoksa Covers API’nin 404 döndürmesini sağlar. Covers API’nin ISBN gibi kimlikler için ayrıca kendi hız sınırı vardır. build_record_url doğrulanmış Work, Edition veya Author kimliğinden katalog adresi üretir. [Covers API](https://openlibrary.org/dev/docs/api/covers)

Varsa ebook_access, has_fulltext, public_scan_b, ia, availability, preview, info_url ve preview_url kaynak bağlamlarıyla korunur. book_access_status yalnızca açık sinyallerden açık erişim, ödünç alma, önizleme, bibliyografik kayıt veya bilinmeyen durum üretir. has_fulltext tek başına açık erişim kanıtı sayılmaz. Legacy preview_url vardır diye kitabın okunabildiği sonucuna varılmaz. Gerçek ödünç alma ve önizleme erişimi zamanla değişebilir. Uygulama bu bağlantıları izlemez ve tam metin veya görsel indirmez. [Books API önizleme](https://openlibrary.org/dev/docs/api/books) · [Search API erişim sinyalleri](https://openlibrary.org/dev/docs/api/search) · [E-kitap erişim sınıfları](https://github.com/internetarchive/openlibrary/blob/master/openlibrary/book_providers.py)

## Extractor, sayfalama ve çalışma özeti

    from etl.extract.open_library_extractor import OpenLibraryExtractor

    with OpenLibraryExtractor() as extractor:
        work = extractor.extract_work("OL893414W", profile="basic")
        candidate_set = extractor.extract_book_candidates(
            title="Dune", author="Frank Herbert", max_results=5
        )
        result = extractor.extract_works(
            candidate_set["related_work_ids"], max_works=2
        )

| Profil | Kapsam |
| --- | --- |
| basic | Work detayı ile eldeki yazar ve kapak referansları. |
| standard | Work, en çok 10 Edition liste kaydı ve en çok 2 Author detayı. Ortam sınırları daha düşükse onlar uygulanır. |
| full | Work, yapılandırılmış sayıda Edition ve Author bilgisi ve seçilen Edition detayları. Sayfa ve HTTP bütçesi geçerlidir. |
| custom | editions, edition_details, authors ve author_works seçilebilir. Edition detayı için baskı listesi önkoşuldur. Yazar eserleri açıkça seçilir. |

extract_edition isteğe bağlı bağımsız Work veya Author ayrıntılarını alır. extract_by_isbn baskıyı kaynak Edition kimliğiyle sunar ve isteğe bağlı Work ilişkilerini açar. extract_author varsayılan olarak sadece Author detayını alır ve istek üzerine azami max_works kadar eser listeler. Eser listesi kendi başına ek baskı ayrıntılarını başlatmaz.

iter_book_pages, iter_author_pages, iter_work_editions ve iter_author_works bellek dostu sayfa akışlarıdır. Sayfa dizini aramada 1, offset listelemede 0’dan başlar. İstemci kontrollü offset hesaplar, yanıttaki URL’leri takip etmez. Boş ve son sayfada durur. Sayfa ve sonuç sınırları kesilmeyi raporlar. Arama ve listeleme için sayfa başına 100 ve ilk 1.000 sonuç konumu yerel koruma sınırlarıdır. Arama dokümantasyonu tüm numFound hacminin erişilebilir olduğunu garanti etmez. Sayfalama sırasında katalog değişebilir ve kesin olmayan toplamlar yaklaşık değer olarak korunur. [Search API](https://openlibrary.org/dev/docs/api/search) · [Authors API sayfalama](https://openlibrary.org/dev/docs/api/authors)

extract_book_candidates kaynak sırasını, aday Work kimliğini, yazar referanslarını ve ham alanları taşır. Aynı başlığı paylaşan farklı eserler saklanır. Sıra, eşleşme kararı veya güven puanı ifade etmez. extract_works, extract_editions, extract_authors ve extract_books_by_isbns sıralı ve sınırlı toplu iş yapar. Başarılı detaylar çalışma kapsamındaki sınırlı önbellekte tekrar kullanılır. Aynı ISBN’nin eşdeğer ISBN-10 ve 978 biçimi toplu sorguda tekilleştirilir. ISBN toplaması doğrudan Edition döndüren ISBN endpoint’ini kullanır. Legacy bibkeys yöntemi önizleme ve bibliyografik sorgular için ayrı sunulur.

Zarflar kaynak, varlık türü ve kimliği, çekme zamanı, profil, güvenli endpoint şablonu, durum, veri, hata, ilişki, dil ve seçilen limitleri taşır. Kaynağın created, last_modified ve revision alanları ham kayıt içindedir. Zorunlu kayıt alınamazsa failed, isteğe bağlı bir çağrı başarısızsa partial_success üretilir. Seçilmeyen kategori zarfın dışında kalır. Başarılı boş bir liste ile hata sonucu eksik kategori birbirinden ayırt edilir. Kayıt ve sayfa sınırları truncated, güvenli API hataları errors alanında görünür. Bir sayfa başarısızsa önceki geçerli sayfalar elde kalır. Kalıcı taşıma, yetki, kota ve sunucu hataları sonraki ağ çağrılarını durdurabilir. Hatalar ham yanıt veya kimlik bilgisi içermez.

Toplu çalışmanın summary alanı UTC başlangıç ve bitişi, süreyi, durum sayılarını, işlenen benzersiz varlıkları, sayfaları, hatalı ve yinelenen kimlikleri ve HTTP ölçümlerini içerir. http_attempts, gerçek taşıma denemelerini kapsar. retry_count, ek retry denemeleridir. redirect_count, güvenli yönlendirmenin ardından fiilen gönderilen ek çağrıyı, redirect_responses ise alınan kabul edilebilir ISBN yönlendirme yanıtını sayar. Bu sayaçlar mantıksal kayıt sayılarından bağımsızdır. Toplam boyutu bilinmeyen ve sınırda kesilen iterator için requested_records null kalır.

## Ham dosyalar ve kullanım koşulları

Toplama varsayılan olarak bellekte kalır. Veri kategorisi için saklama yetkisi doğrulandığında, OpenLibraryExtractor.write_record(record, RawJSONStore(yetkili_kök)) açıkça çağrılabilir. Dizin adları works, editions, authors, searches ve runs olarak sabittir. Dosya adı kimlik, profil ve benzersiz ek içerir. UTF-8, atomik yayın, üzerine yazmama ve Windows uyumlu yol kontrolleri ortak RawJSONStore ile sağlanır. Canlı doğrulama bu yazma yolunu kullanmaz.

Internet Archive, katalog verisi üzerinde yeni hak ileri sürmediğini belirtir ve bazı katkılar veya yargı alanlarında mevcut hakların bulunabileceğini açıklar. Bu bildirim, açıklama, biyografi, görsel ve harici içeriklerin birlikte arşivlenmesi veya yeniden yayımlanması için genel izin sağlamaz. Bu kategorilerin kalıcı saklama ve dağıtım koşulları kayda göre doğrulanmalıdır. Archive.org koşullarının tam metni erişilen sayfada JavaScript gerektirdiğinden bu çalışmada incelenemedi. Open Library düzenli toplu bibliyografik erişim için aylık veri dökümlerini önerir. Kapak kılavuzu kamusal sayfada kaynak adresine bağlantı verilmesini ve tarama yapılmamasını ister. [Lisans bildirimi](https://openlibrary.org/developers/licensing) · [Internet Archive kullanım koşulları](https://archive.org/about/terms) · [Aylık veri dökümleri](https://openlibrary.org/developers/dumps) · [Kapak kullanım kılavuzu](https://openlibrary.org/dev/docs/api/covers)

## Ortam değişkenleri

| Değişken | Varsayılan |
| --- | --- |
| OPEN_LIBRARY_BASE_URL | https://openlibrary.org |
| OPEN_LIBRARY_COVERS_URL | https://covers.openlibrary.org |
| OPEN_LIBRARY_USER_AGENT | CineNexus/1.0 |
| OPEN_LIBRARY_REQUESTS_PER_SECOND | 1 |
| OPEN_LIBRARY_SEARCH_LIMIT | 20 |
| OPEN_LIBRARY_MAX_PAGES | 5 |
| OPEN_LIBRARY_MAX_EDITIONS | 20 |
| OPEN_LIBRARY_MAX_AUTHORS | 5 |
| OPEN_LIBRARY_MAX_AUTHOR_WORKS | 20 |
| OPEN_LIBRARY_DEFAULT_EXTRACTION_PROFILE | standard |
| OPEN_LIBRARY_MAX_HTTP_ATTEMPTS_PER_RUN | 100 |
| OPEN_LIBRARY_LIVE_TEST_ENABLED | false |
| OPEN_LIBRARY_LIVE_TEST_MAX_REQUESTS | 15 |

DEFAULT_LANGUAGE ve ortak REQUEST_TIMEOUT, MAX_RETRIES, RETRY_DELAY, MAX_RETRY_DELAY, RETRY_JITTER ve RETRY_JITTER_MAX değerleri yeniden kullanılır. Yeni sayısal ayarlar sınırlandırılır. Custom profilin kategorileri çağrı sırasında verilir.

## Çevrimdışı ve canlı doğrulama

Çevrimdışı testler gerçek Requests istek hazırlığı ile sentetik bir taşıma adaptörünü kullanır. Olağan Pytest koşusunda TMDb, IMDb ve Open Library entegrasyonları atlanır.

~~~powershell
& .\venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider
~~~

Canlı doğrulama hem open_library_live marker’ını hem süreç içi opt-in ayarını gerektirir. Dune ve Pride and Prejudice aramaları, Dune Work, Frank Herbert Author, beş baskıya kadar Edition listesi, bir baskı detayı ve checksum doğrulamasından geçen ISBN sorgusu denenir. ISBN bulunmazsa bütçe içinde bir farklı kaynak ISBN’si denenebilir. Work detayı extractor’ın basic profiliyle bir kez alınır. Kapak URL kontrolü yalnızca adres oluşturur. Özet, tam API yanıtlarını yazdırmaz. Başarısız istekler, retry ve yönlendirmeler dahil azami 15 taşıma denemesi vardır.

~~~powershell
$env:OPEN_LIBRARY_LIVE_TEST_ENABLED='true'
try {
    & .\venv\Scripts\python.exe -m pytest tests/integration/test_open_library_live.py -m open_library_live -q -s -p no:cacheprovider
} finally {
    $env:OPEN_LIBRARY_LIVE_TEST_ENABLED='false'
}
~~~

Resmi geliştirici, API, kaynak kodu, veri dökümü ve lisans sayfaları 15 Aralık 2026 tarihinde incelendi.



## 15 Aralık 2026 doğrulama kaydı

Başlangıçta 515 çevrimdışı test geçti. Geliştirme sonunda 737 test geçti ve üç opt-in entegrasyon testi atlandı. Aynı sonuç, DNS çözümlemesi ve soket bağlantıları engellenmiş ayrı bir süreçte de alındı. Python sözdizimi ve pip check denetimleri geçti. .env ve .env.example aynı 70 benzersiz değişkeni içeriyor ve üç canlı veya yerel entegrasyon bayrağı kapalı.

İlk opt-in Pytest koşusu 8 HTTP denemesi kullandı. Dune araması ve Work zarfı, Frank Herbert, beş Edition kaydı, seçili baskı, ISBN yönlendirmesi ve kapak adresi doğrulandı. Pride and Prejudice aramasının iki geçerli Work bulması, ilk sürümde testin başarısız raporlanmasına neden oldu. Kontrol düzeltildikten sonra yalnızca ikinci kitabın araması ve örnek Work detay isteği ayrı, opt-in PowerShell süreçlerinde sürdürüldü. Bu işlemler toplam 2 HTTP denemesi kullandı. Baştan tam koşu tekrarlanmadı. Üç süreçte 10/15 deneme, 0 retry ve 1 ISBN yönlendirme isteği ölçüldü. 9 başarılı HTTP yanıtı ve 1 kontrollü 302 alındı. Süreç izinleri işlem sonrasında kapatıldı.

| Kitap veya aday | Work ID | Yazar | Author ID | Aramadaki ilk yayın yılı | Aramadaki baskı sayısı |
| --- | --- | --- | --- | --- | --- |
| Dune | OL893414W | Frank Herbert | OL79034A | 1965 | 155 |
| Pride and Prejudice | OL66554W | Jane Austen | OL21594A | 1813 | 4042 |
| Pride and Prejudice | OL15165350W | Jane Austen | OL21594A | 1813 | 132 |

Dune Work yanıtında first_publish_date yoktu. Açıklama ve konu alanları ile 48 kapak referansı vardı. OL66554W için Work detayı başlığı ve Jane Austen referansını doğruladı, ancak first_publish_date değeri 1853 döndü. Arama indeksi ve Work detayı arasındaki tarih farkı ham alanlarda ayrı kalır. Aynı ilk yayın yılını taşıyan iki adaydan daha çok baskısı olan kayıt yalnızca örnek detay doğrulaması için seçildi.

| ISBN | Edition ID | Work ID | Başlık | Baskı tarihi | Dil |
| --- | --- | --- | --- | --- | --- |
| 9786064312617 | OL62445412M | OL893414W | Dune | 2021 | rum |
| 9780143111580, 0143111582 | OL27106944M | OL893414W | Dune (Penguin Galaxy) | Oct 25, 2016 | eng |

İlk baskı Work’ün beş kayıtlık Edition sayfasından seçildi ve ayrı detay çağrısıyla doğrulandı. İkinci baskı 9780143111580 sorgusunun yönlendirdiği Edition’dır ve yanıt iki ISBN’yi de içerir. Dune için kapak kimliği 11481354 ile M boyutunda URL oluşturuldu. Hiçbir kapak veya tam metin indirilmedi. Ham ve işlenmiş Open Library veri dosyası oluşmadı.
