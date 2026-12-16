# 4.7 — Kitap uyarlamalarının eşleştirilmesi

## Kimlik ve kanıt

[IMDb kimliği P345](https://www.wikidata.org/wiki/Property:P345) veya [TMDb film kimliği P4947](https://www.wikidata.org/wiki/Property:P4947) Wikidata film öğesine bağlanır. İkisi de varsa tutarlı olmalıdır. Tekil filmden [P144](https://www.wikidata.org/wiki/Property:P144) yönünde kaynak esere gidilir. [P31](https://www.wikidata.org/wiki/Property:P31) sınıfı izin verilen edebi türlerden biri olmalıdır. Film, albüm ve olay gibi bilinen diğer sınıflar ayrılır. Bilinmeyen sınıf incelemeye gider. Sonuçsuz arama bir uyarlamanın bulunmadığını kanıtlamaz.

[P50](https://www.wikidata.org/wiki/Property:P50) yazar ilişkisini sağlar. Editör ve çevirmen yazar kabul edilmez. Aynı ad farklı yazar kimliklerini birleştirmez. Bir kişi profiliyle bağlantı için ortak Wikidata kimliği gerekir. [P577](https://www.wikidata.org/wiki/Property:P577) tarihinin yalnız yılı alınır. Gün ve ay hassasiyeti doğrulanmadan 1 Ocak gerçek yayın tarihi yapılmaz. Çoğul yıllar korunur ve incelemeye ayrılır.

```mermaid
erDiagram
    FILM ||--o{ ADAPTATION : dayanir
    WORK ||--o{ ADAPTATION : kaynak
    WORK ||--o{ AUTHORSHIP : yazarlik
    AUTHOR ||--o{ AUTHORSHIP : yazar
    WORK o|--o{ EDITION : baski
    EDITION ||--o{ VOLUME : ISBN
```

## Eser, baskı ve erişim

Wikidata eser anahtarı QID, bağımsız Open Library kaydı ol:OL…W biçimindedir. [P648](https://www.wikidata.org/wiki/Property:P648) ile gelen tekil Work kimliği kaynakta doğrulanır. Birden fazla veya çelişen kimlik ayrı tutulur. Başlık, yazar, tür ve yıl bulguları kimliğin yerini almaz. Open Library Edition ve [Google Books Volume](https://www.wikidata.org/wiki/Property:P675) farklı kaynak kayıtlarıdır. Sağlama basamakları doğrulanmış ISBN-10 ve ISBN-13 eşdeğerleri yalnız baskıyı bağlar. Dil ve başlık farkları inceleme gerekçesi olabilir. İlk yayın yılı baskı tarihinden alınmaz.

Kaynak sözlükleri source alanında özgün açıklama, yazar, bağlantı, kapak, yayıncı, sayfa, dil ve erişim bilgilerini mevcut oldukları ölçüde bellekte tutar. Google Books önizlemesi tam erişim garantisi sağlamaz. Wikidata yapılandırılmış verisi [CC0](https://www.wikidata.org/wiki/Wikidata:Licensing) kapsamındadır. Diğer kaynakların metin ve görselleri için yeniden kullanım hakkı varsayılmaz. Kitap içeriği indirilmez. Yalnız toplu sayaçlar yazılır.

## Kullanım

```python
from etl.transform.book_matching import match_books, query

g = match_books(movies, entities, ol_works=works, editions=editions, volumes=volumes)
films = query(g, work="Q190192")
sources = query(g, movie=438631, section="works")
adapted = query(g, author="Q7934", adapted_only=True, section="works")
books = query(g, work="ol:OL893414W", section="editions")
review = query(g, section="review")
```

```powershell
.\venv\Scripts\python.exe -m etl.transform.book_matching_runner --dry-run
.\venv\Scripts\python.exe -m etl.transform.book_matching_runner --live --limit 8 --json
```

Çevrimdışı koşuda yerel movie.json ve programatik olarak verilen kanıtlar kullanılır. --movie-id tekrarlanabilir. --dry-run rapor yazmaz. Canlı sınır en fazla 10 TMDb, 14 Wikidata, 6 Open Library ve 2 Google Books denemesidir. Google Books canlı örneği Dune ile sınırlıdır. İstekler için otomatik tekrar kapalıdır.

## 16 Aralık 2026 örnekleri

İlk toplu film taramasında 8 TMDb yanıtı, 2 WDQS, 2 Open Library ve 2 Google Books denemesi vardı. WDQS eser yanıtı kesildiği için bu koşunun sekiz sonucu yetersiz kanıt olarak kaldı. İki ön kontrol sorgusundan sonra belirlenen kimliklerle, daha dar özellik kümesi ve bölünebilir sorgularla son kontrolde 4 WDQS, 6 Open Library ve 2 Google Books denemesi yapıldı. Süre 21,93 saniye, bağlantı tablosu tahmini 6.524 bayt. 8/8 seçilmiş filmde kimlik ve P144 → edebi eser doğrulandı. Bu oran uyarlama olduğu bilinen örneklerle sınırlıdır.

| Film TMDb / IMDb / Wikidata | Kaynak eser ve tür | Yazar | Yıl | P648 sonucu |
|---|---|---|---:|---|
| 438631 / tt1160419 / Q60834962 | [Dune](https://www.wikidata.org/wiki/Q190192), roman | Frank Herbert | 1965 | OL893415W, OL893461W, OL893527W aday |
| 238 / tt0068646 / Q47703 | [The Godfather](https://www.wikidata.org/wiki/Q243556), roman | Mario Puzo | 1969 | OL1673263W |
| 70160 / tt1392170 / Q212965 | [The Hunger Games](https://www.wikidata.org/wiki/Q11678), roman | Suzanne Collins | 2008 | OL5735363W |
| 4348 / tt0414387 / Q270385 | [Pride and Prejudice](https://www.wikidata.org/wiki/Q170583), roman | [Jane Austen](https://www.wikidata.org/wiki/Q36322) | 1813 | OL66554W yıl çelişkisi |
| 278 / tt0111161 / Q172241 | [Rita Hayworth and Shawshank Redemption](https://www.wikidata.org/wiki/Q968314), novella | Stephen King | 1982 | OL14917451W |
| 120 / tt0120737 / Q127367 | [The Fellowship of the Ring](https://www.wikidata.org/wiki/Q208002), roman cildi | J. R. R. Tolkien | 1954 | OL14933414W, OL15331214W, OL43656271W aday |
| 121 / tt0167261 / Q164963 | [The Two Towers](https://www.wikidata.org/wiki/Q332388), roman cildi | J. R. R. Tolkien | 1954 | OL21371538W, OL27479W aday |
| 122 / tt0167260 / Q131074 | [The Return of the King](https://www.wikidata.org/wiki/Q332581), roman cildi | J. R. R. Tolkien | 1955 | OL27455W, OL27516W aday |

Kaynaklarda P31 genel edebi eser sınıfı verdi. Alt türler ve eksik Jane Austen etiketi bağlantılı Wikidata öğelerinden ayrıca doğrulandı. Program bu alt türleri tahmin etmez. Eser ve yazar sayaçları ayrı kaynak kimliklerini sayar. 10 eser referansı ve 10 yazar referansı içinde 8 Wikidata eseri ve 6 farklı P50 kimliği bulunur.

3 tekil Open Library eser eşleşmesi ve bir Google Books baskı eşleşmesi var. Dune baskısı OL27106944M ile ydQiDQAAQBAJ, ISBN 9780143111580 üzerinden eşleşti. Başlık farkı incelemede. Bağlı OL893414W, Wikidata adaylarından farklı olduğundan otomatik eser bağlantısı kurulmadı. Diğer örneklerde Google Books ve ISBN doğrulanmadı. Toplam dört çoğul Work adayı ve üç alan çelişkisi bulunuyor.

18 yeni testle normal ve ağ engelli koşularda 1.257 test geçti, 7 entegrasyon testi atlandı. compileall, pip check ve Git denetimi başarılı.
