# CineNexus yerel API kılavuzu

17 Aralık 2026 · Aşama 6 · [İlerleme](progress.md) · [Yerel katalog](mongodb_load.md) · [Postman koleksiyonu](../backend/CineNexus.postman_collection.json)

## İlk sorgu

Proje kökünde, mevcut Python 3.12 sanal ortamı ve yerel MongoDB çalışırken PowerShell'den başlatın.

```powershell
.\venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

1. [Hazır olma kontrolünü](http://127.0.0.1:8000/ready) açın. `status` değeri `ready` olmalı. İlk açılışta MongoDB'ye ulaşılamazsa uygulama başlamaz. Yerel hizmeti ve [bağlantı ayarlarını](mongodb_load.md) kontrol edin.
2. [Swagger UI](http://127.0.0.1:8000/docs) içinde **Filmler** bölümündeki `GET /api/v1/movies` işlemini açın. **Try it out** ile `page_size` alanına `1` yazıp **Execute** seçin. Örnek katalogda `total` değeri 3 olur ve ilk sayfada tek film görünür.
3. [Dune detayını](http://127.0.0.1:8000/api/v1/movies/438631) açın. `books` içindeki bir eserin `id` değerini kitap detayında kullanarak yazarlarına ve uyarlamalarına ulaşabilirsiniz. `music` içindeki ilişkiler albümü ve besteciyi ayrı gösterir.
4. Sunucuyu başlattığınız terminalde **Ctrl+C** ile durdurun.

[OpenAPI şeması](http://127.0.0.1:8000/openapi.json) ve [ReDoc](http://127.0.0.1:8000/redoc) da kullanılabilir. Tarayıcı, [FastAPI'nin varsayılan belge arayüzleri](https://fastapi.tiangolo.com/how-to/custom-docs-ui-assets/) için dışarıdan JavaScript ve stil dosyaları yükleyebilir. JSON şeması ve katalog sorguları yerelde çalışır.

## Uç noktalar

Toplam 23 GET işlemi bulunur. `/health` çalışan uygulamayı, `/ready` MongoDB ping sonucunu gösterir. Tablodaki diğer yolların önüne `/api/v1` gelir.

| Yol | Dönen içerik |
|---|---|
| `/movies`, `/movies/{movie_id}` | Film kartları ve filmle ilişkili kişiler, kitaplar, müzikler |
| `/actors`, `/actors/{person_id}` | Oyuncular ve oynadıkları karakterler |
| `/directors`, `/directors/{person_id}` | Yönetmenler ve yönettikleri filmler |
| `/people/{person_id}` | Kişinin bütün film görevleri |
| `/books`, `/books/{book_id}` | Eserler ve ilişkili yazarlar, filmler, baskılar |
| `/authors`, `/authors/{author_id}` | Yazarlar ve eserleri |
| `/soundtracks`, `/soundtracks/{soundtrack_id}` | Film müziği albümleri ve ilişkili filmler, baskılar |
| `/releases/{release_id}` | Albüm baskısındaki sıralı parçalar ve kayıtları |
| `/artists`, `/artists/{artist_id}` | Müzik sanatçıları, bestelerini yaptıkları filmler ve kayıtlar |
| `/search` | Kayıt türü, görünen ad ve kimlikler |
| `/analytics/overview` | Altı katalog türünün sayıları, uyarlama ve albüm bağlantısı olan benzersiz filmler |
| `/analytics/years`, `/analytics/genres` | Vizyon yılı ve tür dağılımları ile eksik alan sayıları |
| `/analytics/ratings` | IMDb ve TMDb için ayrı ayrı puanlı ve eksik film sayısı, film başına eşit ağırlıklı ortalama |

Detaylarda `id` 24 karakterlik MongoDB ObjectId metnidir. Varsa Wikidata kimliği de kullanılabilir. Film ve kişi detayları ayrıca sayısal TMDb kimliğini ve ilgili IMDb biçimini kabul eder. Örnek film için `438631`, `tt1160419` ve `Q60834962` aynı kaydı getirir. Oyuncu ve yönetmen gibi görevler film bağlantılarından belirlenir. IMDb kaynağındaki birden çok karakter aynı oyunculuk satırında birlikte görünür. Bir detayda her ilişki grubu en fazla 100 kayıt içerir. Herhangi bir grupta daha fazla kayıt varsa `truncated` değeri `true` olur.

## Arama, filtreler ve sayfalama

| İşlem | Swagger alanları | Örnek katalogda beklenen |
|---|---|---|
| Film ara | `/search` üzerinde `q=yuzuk`, `kind=movies` | Yüzük Kardeşliği sonucunu içerir |
| Yönetmene göre filtrele | `/movies` üzerinde `director_id=Q4465` | Peter Jackson'ın filmi |
| Kitap bul | `/books` üzerinde `year=1965` | Dune |
| İkinci sayfayı al | `/movies` üzerinde `page=2`, `page_size=1`, `sort=title` | İkinci film, önceki ve sonraki sayfaya geçiş mümkün |

- Aramada `q` zorunludur. Baştaki ve sondaki boşluklar temizlenir. Sınır 1–80 karakterdir. Türkçe harfler ile ASCII karşılıkları birlikte aranır. Özel karakterler düz metin olarak işlenir. `kind` seçenekleri `movies`, `people`, `books`, `authors`, `soundtracks` ve `artists` değerleridir. Sonuçlar ad, tür ve kimliğe göre sıralanır.
- Listelerde isteğe bağlı `q`, `sort` ve `order` alanları vardır. `order` değeri `asc` veya `desc` olabilir. Eşit değerlerde kimlik sıralamayı sabit tutar. Eksik sayısal değerler sona gider.
- Filmlerde `year`, `min_year`, `max_year`, `genre`, `language`, `country`, `min_rating` (IMDb, 0–10), `actor_id` ve `director_id` birlikte kullanılabilir. Sıralama anahtarları `title`, `release_year`, `runtime_minutes`, `imdb_rating` ve `tmdb_rating` değerleridir.
- Kitaplarda `kind` eser türünü, `year` ilk yayın yılını filtreler. Sıralama başlık veya `first_publish_year` ile yapılır. Albümlerde `title`, kişi, yazar ve sanatçı listelerinde `name` geçerlidir.
- Liste ve aramada `page` 1–10.000, `page_size` 1–100 aralığındadır. Varsayılan ilk sayfa ve 20 kayıttır. Yanıtta `items`, `page`, `page_size`, `total`, `pages`, `has_next` ve `has_previous` bulunur. Son sayfayı aşan istek boş liste döndürür.
- Yıl ve tür gruplarında `limit` 1–250 arasındadır ve varsayılanı 100'dür. Fazla grup varsa `truncated` işaretlenir. Bir film birden fazla türde sayılabilir. Hiç puan yoksa ortalama `null` olur.

## Hata yanıtları ve sınırlar

Hata gövdesi `code`, `message` ve `fields` alanlarından oluşur. Kayıt veya yol bulunamazsa 404, yöntem desteklenmiyorsa 405, kimlik biçimi ya da filtre geçersizse 422, katalog yanıtı oluşturulamazsa 500 döner. Çalışırken MongoDB bağlantısı kesilirse 503 ile `Retry-After` başlığında 5 saniye bildirilir.

Katalog işlemleri salt okunur. [Üyelik API’si](membership.md) ayrı bir uygulama olarak aynı sunucuda çalışır. Dış yayın kapsam dışıdır. 18 Aralık 2026 itibarıyla 25.000 film ve 102.521 oyuncu var. Filmler imdb_vote_count ile sıralanabilir. featured sıralaması görseli bulunan üç filmi öne alır. Kişi kaynak kimliklerinden tmdb_id eksik olabilir.

## Testleri tekrarlama

Çevrimdışı HTTP testlerinde sahte veritabanı kullanılır.

```powershell
.\venv\Scripts\python.exe -m pytest tests/test_backend.py -q
```

Yerel testler Aşama 5'teki örnekleri bekler ve ayrı sunucu başlatmayı gerektirmez. Her testten önce ve sonra 18 koleksiyonun sıralı BSON içeriğinin SHA-256 özeti karşılaştırılır. Aynı sırada veri yüklemesi yapılması karşılaştırmayı etkiler.

```powershell
$env:CINENEXUS_BACKEND_TEST = "1"
try {
    .\venv\Scripts\python.exe -m pytest tests/integration/test_backend_local.py -m backend_local -q -rs
} finally {
    Remove-Item Env:CINENEXUS_BACKEND_TEST
}
```

Sunucu açıkken [koleksiyonu](../backend/CineNexus.postman_collection.json) Postman'e aktarın ve `baseUrl` değerini yerel adreste bırakın. Koleksiyon üç filmli örnek için hazırlanmıştır. Hata senaryolarında 404, 405 ve 422 beklenir. [Newman](https://learning.postman.com/reference/newman-cli/command-line-integration-with-newman/) ile komut satırında da çalıştırılabilir. İlk çalıştırmada npm paketi indirilebilir.

```powershell
npx.cmd --yes newman@6.2.3 run backend/CineNexus.postman_collection.json
```

17 Aralık 2026 doğrulamasında Swagger UI 23 GET işlemi gösterdi. Film listesi HTTP 200 ile üç kayıt döndürdü. Newman ile 31 istek ve 62 doğrulama başarılı oldu. [Tam test kaydı](progress.md)
