# 4.9 — Dijital yayın platformu bilgilerinin eşleştirilmesi

## Kaynak, haklar ve atıf

17 Aralık 2026 tarihinde incelenen [TMDb Watch Providers](https://developer.themoviedb.org/reference/movie-watch-providers) ülke başına sağlayıcı ve izleme seçeneklerini verir. JustWatch atfı zorunludur. Kullanıcıya “Yayın verileri JustWatch tarafından sağlanmaktadır” bilgisi gösterilmelidir. Yanıttaki bağlantı TMDb izleme sayfasıdır. Doğrudan platform film adresi çıkarılamaz. [JustWatch ortaklık belgeleri](https://apis.justwatch.com/docs/) ayrı erişim koşullarına tabidir. Özel JustWatch API veya scraping kullanılmaz.

[TMDb SSS](https://developer.themoviedb.org/docs/faq) ticari olmayan kullanımlarda atıf ister. Hakkında veya Katkılar bölümünde onaylı, uygulama markasından daha az belirgin TMDb logosu ve şu bildirim kullanılmalıdır.

> This product uses the TMDB API but is not endorsed or certified by TMDB.

Ticari kullanım için TMDb ile lisans görüşmesi gerekir. Sağlayıcı logoları için marka hakkı varsayılmaz. [Tam sözleşme](https://www.themoviedb.org/api-terms-of-use) bu incelemede erişilemedi. Önbellek süresi, geçmişi saklama ve yeniden yayımlama izinleri doğrulanmadı. Uygulama ticari yayına hazır sayılmamıştır. Yalnız sayısal rapor diske yazılır. Görseller, yanıtlar ve teklif geçmişi arşivlenmez.

[JustWatch doğrudan ortaklık belgeleri](https://apis.justwatch.com/docs/api/) markalı bağlantı koşullarını açıklar. Bu projede TMDb aracılığıyla sağlanan bağlantı kullanılır. Doğrudan ortaklık hakkı veya sağlayıcı logolarını serbestçe dağıtma izni varsayılmaz.

## Model ve veri akışı

[Platform dizini](https://developer.themoviedb.org/reference/watch-providers-movie-list) watch_region ile sınırlanabilir. [Bölge listesi](https://developer.themoviedb.org/reference/watch-providers-available-regions) geçerli bir ISO 3166-1 kodunun TMDb desteğiyle karıştırılmasını önler. Bir film için tüm ülkeler tek Watch Providers yanıtından alınır.

```mermaid
erDiagram
    MOVIE ||--o{ OBSERVATION : gozlem
    REGION ||--o{ OBSERVATION : bolge
    OBSERVATION ||--o{ OFFER : secenek
    PROVIDER ||--o{ OFFER : saglar
    ACCESS_TYPE ||--o{ OFFER : tur
```

Kaynak film kimliği TMDb ID, mantıksal referans film:tmdb:<id> biçimindedir. IMDb ID ayrı kalır. Platformun provider:tmdb:<id> kimliği ad değişiminden bağımsızdır. Aynı adı taşıyan paketler ayrı ID ile korunur. Bölge profili destek durumunu ve varsa kaynak adlarını tutar. Platform görüntüleme sırası ülke önceliğine, ardından teklifteki display_priority alanına dayanır. Bu değer kalite ölçüsü değildir.

[TMDb izleme türleri](https://developer.themoviedb.org/reference/discover-movie) için access_type özgün alan, option uygulama alanıdır.

| Kaynak | Ortak seçenek | Kullanıcı gösterimi |
|---|---|---|
| flatrate | subscription | Abonelik |
| rent | rental | Kiralama |
| buy | purchase | Satın alma |
| free | free | Ücretsiz |
| ads | ad_supported | Reklam destekli |

Abonelik ücretsiz erişim sayılmaz. Teklif fiyat, dublaj, altyazı, çözünürlük veya kalite kanıtı sağlamaz. Gelecekte fiyat için ayrı tutar, para birimi, doğrulama zamanı ve kaynak gerekecektir.

İlişki anahtarı film, ülke, platform ve kaynak seçeneği üzerinden deterministik üretilir. Gözlem anahtarı ayrıca zaman, varsa gözlem kimliği ve istek durumunu taşır. Özdeş teklifler tekilleşir. Aynı anahtardaki çelişkili teklifler inceleme grubuna taşınır. Farklı zamanlardaki aynı ilişki korunur. Saat dilimi olmadan UTC varsayılmaz. observed_at gözlem, fetched_at toplama, source_updated_at kaynak güncelleme, last_verified_at son doğrulama anıdır.

Başarılı bölge gözlemleri available veya açıkça boş listelerde no_offers_found olur. Son başarı güncel görünümü belirler. region_not_listed, unsupported_region, unknown, missing_provider_data, invalid_provider_data, conflicting_availability ve API hataları önceki başarıyı silmez. 401, 403 ve 429 api_access_restricted olarak işaretlenir. Tarihli gözlemlerin güncelliği isteğe bağlı max_age_days ile değerlendirilir. Süre proje tercihidir. Varsayılan otomatik eskime yoktur. stale_observation geçmiş sorgusunda kalır.

Özgün listeler Pandas DataFrame ve explode ile film ve ülke bilgisi korunarak açılır. Boş listeler açılmaz. Bellek ölçümleri memory_usage(deep=True) ile alınır. İşlem parçalıdır, çıktı belleği teklif sayısıyla büyür. Tüm süreç belleği bu ölçüme dahil değildir.

## Kullanım

```powershell
.\venv\Scripts\python.exe -m etl.transform.provider_matching_runner --source tmdb --region TR --limit 10 --dry-run
.\venv\Scripts\python.exe -m etl.transform.provider_matching_runner --source tmdb --region TR --live --json
.\venv\Scripts\python.exe -m etl.transform.provider_matching_runner --source tmdb --all-regions --limit 20 --live --json
```

Varsayılan çevrimdışı giriş data/raw/tmdb/movie.json dosyasıdır. Dosya yoksa sıfır satır döner. --movie-id tekrarlanabilir. Canlı örnek listesi 10 filmdir. --limit yalnız üst sınırdır. En fazla 24 HTTP denemesi içinde bölge ve platform dizini, film detayları, izleme seçenekleri ve tekrarlar sayılır. --dry-run yazmayı engeller. Ağ kullanımı ayrıca --live gerektirir. --json yalnız sayısal kalite özetini data/processed/provider_matching altında saklar.

```python
from etl.transform.provider_matching import match_providers, query

g = match_providers(movies, regions=("TR", "US", "DE", "GB"), chunk_size=10)
tr = query(g, movie=157336, option="subscription")
all_countries = query(g, movie=157336, region=None)
history = query(g, period="history", observations=True)
films = query(g, provider_ids=[8, 9], films_only=True, review=False)
```

watch_url doğrulanmış TMDb sayfasıdır. Logo adresi mevcut TMDb görsel yardımcısından üretilir. Doğrudan izleme ve resmî site bağlantıları doğrulanmadıkça boş bırakılır. Girdi zamanı bilinmiyorsa kaynağın güncelliği garanti edilmez.

## 17 Aralık 2026 doğrulaması

TMDb / JustWatch · 16 Aralık 22.23 UTC, Türkiye saatiyle 17 Aralık 01.23. İlk çalışmada 22/24 HTTP denemesi, 0 tekrar, 0 API hatası. 10 benzersiz filmden 10'unda teklif bulundu. 137 bölge, 156 teklif sağlayıcısı, 194 platform profili ve 5.699 benzersiz ilişki işlendi. 2.185 abonelik, 1.814 kiralama, 1.666 satın alma, 4 ücretsiz ve 30 reklamlı seçenek vardı. 1.149 gözlemin 1.139'u available, 10'u conflicting_availability. Geçersiz bölge sayacı 1. Tekrar, eksik platform kimliği ve geçersiz URL sayıları sıfır. İki filmlik parçalarla dönüşüm 0,144 sn, tüm çalışma 40,45 sn sürdü. En büyük parça DataFrame ölçümü 462.699 bayt, süreç belleğini göstermez.

İlk konsol çıktısı kesildiğinden aynı TMDb kimlikleriyle yalnız dizinler ve film teklifleri yeniden sorgulandı. 12/12 HTTP denemesi, toplam 34. Çelişkilerin tamamı GG kodundan geldi. Film yanıtlarında gelen bu kod desteklenen bölgelerle eşleşmedi. İnceleme için ayrıldı.

| Bölge | Abonelik | Kiralama | Satın alma | Ücretsiz | Reklamlı |
|---|---:|---:|---:|---:|---:|
| TR | 23 | 10 | 12 | 0 | 0 |
| US | 35 | 68 | 50 | 0 | 5 |
| DE | 53 | 86 | 75 | 0 | 1 |
| GB | 48 | 48 | 48 | 1 | 1 |

Bunlar film-platform-seçenek sayılarıdır. 16 Aralık 2026 22.25.02–05 UTC aralığında on Türkiye gözlemi de available durumundaydı. Türkiye'de dokuz filmde abonelik seçeneği vardı. The Shawshank Redemption için yalnız kiralama ve satın alma döndü. Sonuçlar değişebilir. Ham yanıt ve teklif geçmişi diske yazılmadı.

## Test kanıtı

44 odaklı test geçti. Tam pakette ve ağ engellenmiş tekrarında ayrı ayrı 1.333 geçti, 0 başarısız, 7 atlandı. Altı canlı kaynak ve bir yerel IMDb arşivi testi varsayılan olarak kapalıydı. Ayrı canlı kontrol bu testlerin yerine sayılmadı. compileall, pip check ve git diff --check başarılı. Ortam şablonu ve yerel ayarlarda aynı 94 değişken adı var.
