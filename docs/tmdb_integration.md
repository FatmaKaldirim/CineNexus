# CineNexus TMDb entegrasyonu

TMDb, CineNexus için film, kişi, ekip, seri, tür, şirket ve yayın platformu verilerinin toplandığı kaynaktır. Bu aşamanın çıktısı kaynak kimlikleri ve UTC zaman damgası içeren ham zarflardır. Normalizasyon, farklı kaynakların eşleştirilmesi ve MongoDB aktarımı sonraki ETL aşamalarında ele alınır.

## İstemci ve kimlik doğrulama

`TMDbClient`, mevcut `BaseClient` üzerinden HTTPS, `Session`, güvenli hatalar, loglama, retry ve `Retry-After` davranışlarını kullanır. Varsayılan istemciler aynı süreçte yapılandırılmış istek hızını paylaşır. İstenirse bir `RateLimiter` veya `RetryPolicy` enjekte edilebilir. Saniyede dört istek CineNexus’un yerel varsayılanıdır. [TMDb hız sınırlama rehberi](https://developer.themoviedb.org/docs/rate-limiting)

`TMDB_ACCESS_TOKEN` yalnızca `Authorization: Bearer` başlığında kullanılır. `TMDB_API_KEY` mevcut ortam ayarı olarak korunur. İstemci oluşturulurken ağ isteği yapılmaz. [TMDb kimlik doğrulama](https://developer.themoviedb.org/docs/authentication-application)

| Kapsam | Yöntemler |
| --- | --- |
| Film | Detay, ekip, görsel, video, anahtar kelime, harici kimlik, benzer film, öneri, yayın platformu, yayın tarihi, çeviri |
| Liste | Discover, film arama, popüler, yüksek puanlı, yaklaşan, vizyondaki ve günlük veya haftalık trend filmler |
| Kişi | Detay, filmografi, harici kimlik, profil görseli, arama ve popüler kişiler |
| Referans | Seri ve şirket detayı ile görselleri, film türleri, film platform kataloğu, platform bölgeleri ve API yapılandırması |

Uç nokta parametreleri ilgili v3 referansına göre seçilir. Film ve kişi aramalarında varsayılan yetişkin içerik filtresi kapalıdır. Bölge ve dil, ilgili uç nokta destekliyorsa gönderilir. Discover filtreleri arasında bölge, dil, tarih, puan, ekip, şirket, tür ve platform seçenekleri bulunur. Sayfa boyutu TMDb tarafından belirlenir. [TMDb v3 OpenAPI dizini](https://developer.themoviedb.org/openapi) · [Discover](https://developer.themoviedb.org/reference/discover-movie) · [Film arama](https://developer.themoviedb.org/reference/search-movie)

## Sayfalama ve toplama

`iter_pages()` başlangıç sayfası ile sayfa ve benzersiz sonuç sınırlarını uygular. Her çıktı API’nin sayfa, toplam sayfa ve toplam kayıt bilgisini, o sayfada alınan ve atlanan kayıt sayılarını korur. Tekrarlı kimlikler elenir. Boş veya son sayfa işlemi sonlandırır. Beklenmeyen sayfa numarası hata üretir. TMDb’nin sayfa üst sınırı 500’dür. Trend uç noktası yalnızca dil parametresini belgelediği için istemci tek yanıt alır. [TMDb hata kodları](https://developer.themoviedb.org/docs/errors) · [Trend filmler](https://developer.themoviedb.org/reference/trending-movies)

```python
from etl.extract.tmdb_extractor import TMDbExtractor

with TMDbExtractor() as extractor:
    record = extractor.extract_movie(157336, profile="standard")
    listing = extractor.extract_discovered_movies(
        {"with_genres": [12, 18], "vote_count.gte": 100}, max_results=10
    )
    run = extractor.extract_movies(listing["movie_ids"], max_movies=2)
```

| Profil | Film bileşenleri |
| --- | --- |
| `basic` | Detay ve harici kimlikler |
| `standard` | Detay, ekip, anahtar kelimeler, harici kimlikler ve yayın platformları |
| `full` | Standard profil ile görseller, videolar, benzer filmler, öneriler, yayın tarihleri ve çeviriler |

`categories` ile özel seçim yapılabilir. Detay her seçim için zorunludur. Varsayılan birleşik istekte desteklenen ekip, anahtar kelime, harici kimlik, video ve görsel bileşenleri eklenebilir. Eklenen bölüm eksik veya beklenen yapının dışındaysa ilgili uç nokta ayrı çağrılır. Film görselleri için birleşik ve ayrı çağrılar aynı istemci dilini kullanır. Sağlayıcılar, benzer filmler ve öneriler ayrı çağrılar olarak toplanır. TMDb bir istekte en çok 20 ek bileşen kabul eder. [Append to Response](https://developer.themoviedb.org/docs/append-to-response) · [Film detayları](https://developer.themoviedb.org/reference/movie-details)

Film zarfları kaynak ID, UTC zamanı, kullanılan dil ve bölge, profil, güvenli uç nokta şablonları ve durum taşır. Ham API bileşenleri `data` alanında ayrı kalır. Filmografideki `id`, bilinmeyen bütçe veya gişe için dönen `0` ve diğer ham alanlar korunur. Bütçe ve gişe sıfırları normalizasyon aşamasında değerlendirilmelidir. Koleksiyon parçaları TMDb’deki seriyi temsil eder. Özel maratonların sırası ayrı ürün kuralları gerektirir.

Zorunlu detay hatası `failed`, isteğe bağlı bileşen hatası `partial_success` üretir. Yetkilendirme hatası ve tükenen veya ertelenen retry bütçesi sonraki filmlere geçilmesini durdurur. Liste sayfası hatası önceki sayfaları ve hata ayrıntısını birlikte bırakır. Liste toplama varsayılan olarak sadece liste ve ID döndürür. `with_details=True` sınırlı detay toplamayı açar. Discover dil veya bölge filtreleri liste özetine yansır, isteğe bağlı film detaylarının zarfı o detayları alan istemcinin dilini ve bölgesini gösterir.

Çalışma özeti istenen ve işlenen kayıtları, sonuç durumlarını, tekrarları, süreyi ve gerçek taşıma denemelerini ayırır. Retry girişimleri de `http_attempts` sayısına dahildir. Harici istemci bir girişim sayacı sunamıyorsa bu alan `null` olur. Dışarıdan verilen istemciyi sahibi kapatır.

## Yayın platformları ve görseller

`get_movie_watch_providers()` bütün ülkeleri ve abonelik, kiralama, satın alma, ücretsiz ve reklam destekli kategorileri korur. `get_movie_watch_providers_for_region()` seçili ülkeye bakar ve ülke kaydı eksikse `None` döndürür. Uygunluk zamanla değişir. Sağlayıcı yanıtındaki `link`, TMDb’nin sağladığı uygunluk sayfasına yönelir. Bu veri gösterilirken JustWatch atfı gerekir. TMDb içeriği için ayrıca TMDb atıf şartları geçerlidir. [Watch Providers ve JustWatch atfı](https://developer.themoviedb.org/reference/movie-watch-providers) · [TMDb atıf koşulları](https://developer.themoviedb.org/docs/faq)

`build_image_url()` güvenli bir dosya yolu ile yapılandırılan CDN tabanından URL kurar. `get_configuration()` geçerli görsel boyutlarını yeniler. Eksik görsel için `None` döner. SVG için `original` kullanılır. Video yardımcısı YouTube ve Vimeo için güvenli izleme URL’leri üretir ve diğer sitelerde ham video kaydını kullanıma bırakır. [TMDb görselleri](https://developer.themoviedb.org/docs/image-basics) · [Yapılandırma](https://developer.themoviedb.org/reference/configuration-details)

## Ham JSON saklama

Toplama işlemleri verileri varsayılan olarak bellekte tutar. `RawJSONStore` açıkça çağrıldığında yetkili ham zarfları UTF-8 JSON olarak saklayabilir. Varsayılan kök `Config.RAW_DATA_DIR / "tmdb"` yoludur. Dosya adları kaynak ID, dil, bölge ve profil ile ayrılır. Özel seçimlerde kategorilerden türetilen bir imza kullanılır. Güvenli yol denetimi dizin dışına çıkışı, Windows aygıt adlarını ve bağlantılı alt yolları reddeder.

Yazma aynı dizindeki geçici dosya üzerinden yayınlanır. Varsayılan oluşturma, eşzamanlı yazan süreçler arasında mevcut dosyanın üzerine yazılmasını engeller. Açık `overwrite=True` ile atomik değiştirme kullanılabilir. Resmi koşulların tam metnine bu doğrulamada erişilemediği için kalıcı arşivleme izni açık konudur. Canlı doğrulama yalnızca bellekte çalışır. [Resmi kullanım koşulları](https://www.themoviedb.org/documentation/api/terms-of-use)

TMDb’nin resmi SSS sayfası ticari olmayan kullanımı kaynak gösterme şartına bağlar. Ticari kullanım için TMDb lisans ekibiyle görüşülür. Atıf, uygulamanın Hakkında veya Katkıda Bulunanlar bölümünde yer alır. Onaylı TMDb logosu uygulamanın ana markasından daha az belirgin kullanılır ve resmi biçimi korunur. Uygulamada şu bildirim görünür biçimde yer alır: “This product uses the TMDB API but is not endorsed or certified by TMDB.” [TMDb kaynak gösterme ve ticari kullanım koşulları](https://developer.themoviedb.org/docs/faq)

## Yapılandırma ve test

| Değişken | Varsayılan | Amaç |
| --- | --- | --- |
| `TMDB_REQUESTS_PER_SECOND` | `4` | Paylaşılan yerel istek hızı |
| `TMDB_MAX_PAGES` | `5` | Sayfalama varsayılan üst sınırı |
| `TMDB_INCLUDE_ADULT` | `false` | Arama ve keşifteki yetişkin içerik filtresi |
| `TMDB_USE_APPEND_TO_RESPONSE` | `true` | Film bileşenlerini birleştirme |
| `TMDB_DEFAULT_EXTRACTION_PROFILE` | `standard` | Varsayılan film profili |
| `TMDB_LIVE_TEST_ENABLED` | `false` | Canlı kontrol için açık tercih |
| `TMDB_LIVE_TEST_MAX_REQUESTS` | `20` | Retry dahil canlı HTTP girişimi bütçesi, doğrulama üst sınırı 20 |

```powershell
$env:PYTHON_DOTENV_DISABLED = "1"
& "venv/Scripts/python.exe" -m pytest tests/ -v
& "venv/Scripts/python.exe" -m compileall etl tests
& "venv/Scripts/python.exe" -m pip check
```

### Canlı doğrulama

Normal Pytest çalıştırması canlı testi atlar. Aşağıdaki komutu yeni bir PowerShell oturumunda çalıştırmak, canlı testi yalnızca o oturum için etkinleştirir. Kök `.env` içindeki token süreç içinde okunur. Komut sonunda izin değişkeni temizlenir.

```powershell
$env:TMDB_LIVE_TEST_ENABLED = "true"
try {
    & "venv/Scripts/python.exe" -m pytest tests/integration/test_tmdb_live.py -m tmdb_live -s
} finally {
    Remove-Item Env:TMDB_LIVE_TEST_ENABLED
}
```

Kontrol Interstellar filmindeki IMDb kimliğini ve seçili bileşenleri, arama ve IMDb kimliğiyle bulunan Dune (2021) filmini ve varsa seri kaydını, film ekibinden seçilen bir kişiyi ve en fazla iki popüler film sayfasını kapsar. İstekler yalnızca resmi TMDb v3 adresine GET olarak gönderilir. Retry girişimleri toplam bütçeye dahildir. Çıktı doğrulama durumları, sayımlar ve herkese açık kaynak kimlikleriyle sınırlıdır. Çevrimdışı testler sentetik token ve API yanıtları kullanır.
