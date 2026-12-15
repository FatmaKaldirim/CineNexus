# Spotify API ve film müziği adayları — 3.11

16 Aralık 2026. CineNexus, Spotify kataloğundaki kayıtları ileride Spotify’da Dinle bağlantısı sunmak için bellekte inceler. Ses indirme, oynatma, kullanıcı hesabına erişme, MongoDB yükleme ve arayüz bu aşamanın dışında.

## Kimlik ve sınırlar

[Client Credentials](https://developer.spotify.com/personal/documentation/web-api/concepts/client-credentials-flow) ile sunucu, SPOTIFY_CLIENT_ID ve SPOTIFY_CLIENT_SECRET kullanarak accounts.spotify.com/api/token adresine Basic doğrulamalı form POST gönderir. Token yalnızca istemci belleğindedir. Monoton saat ve expires_in ile süresi izlenir. En fazla 30 saniye erken yenilenir. Katalog 401 döndürürse bir kez yeni token istenir. Refresh token veya kullanıcı oturumu yoktur.

İki BaseClient taşıyıcısı farklı HTTPS hedefleri kullanır. Oturum başlıkları temizlenir. API isteklerine Bearer eklenir. Yönlendirme izlenmez. Uygulama loglarında anahtar, token ve ham gövde tutulmaz. Özel debug veya HTTP kayıt kancaları açılmamalıdır. Yerel hız saniyede bir deneme, SPOTIFY_MAX_HTTP_ATTEMPTS varsayılanı 40. Token ve tekrarlar aynı bütçededir. 403 ve 429 istemciyi durdurur. 429 sonrasında [hız sınırı](https://developer.spotify.com/documentation/web-api/concepts/rate-limits) ve Retry-After dikkate alınmadan yeniden başlatılmamalıdır. Geçici 5xx için ortak retry politikası uygulanır.

[Spotify erişim katmanları](https://developer.spotify.com/personal/documentation/web-api/concepts/access-tiers) belgesine göre Personal uygulama sahibi Premium gerektirir. Premium üyeliği Business yetkisi veya tüm endpoint’lere erişim sağlamaz. Uygulamanın katmanı Dashboard üzerinden doğrulanmadı. Canlı sonuçlar yalnızca denenmiş yolları kanıtlar.

## İstemci ve extractor

| Metot | Katalog GET yolu |
|---|---|
| search(kind, query, limit=5, offset=0) | [search](https://developer.spotify.com/personal/documentation/web-api/reference/search), tür track, album veya artist. Yerel üst sınır 10 |
| search_soundtracks(film, composer, year=None) | search, albüm ve sanatçı filtreleri |
| get_detail(kind, identifier) | tracks/{id}, albums/{id}, artists/{id} |
| album_tracks(identifier, limit=20, offset=0) | [albums/{id}/tracks](https://developer.spotify.com/personal/documentation/web-api/reference/get-an-albums-tracks) |

```python
from etl.extract.spotify_extractor import SpotifyExtractor

with SpotifyExtractor() as source:
    result = source.extract_candidates(
        "album", film="Dune", composer="Hans Zimmer", year=2021
    )
    for item in result["data"]["candidates"]:
        if item["spotify_url"]:
            album_link = item["spotify_url"]
```

extract_candidates ilk sayfayı getirir. film ve album albüm adına, composer ve artist sanatçı kredisine, track şarkıya, year yayın yılına ve isrc kayıt kimliğine göre arar. Besteci sanatçı olarak listelenmemiş olabilir. Yıl filtresi yeniden baskıları dışarıda bırakabilir. MusicBrainz MBID ile Spotify ID ayrı tutulur. MusicBrainz kaydından kullanıcı tarafından verilen ISRC için exact_isrc kayıt düzeyinde eşitlik, isrc_conflict farklılık, candidate yetersiz kanıt anlamına gelir. Film ilişkisi otomatik kurulmaz.

extract_entity(kind, identifier) tür ve kimliği denetler. source, source_id, entity_type, fetched_at (UTC), status, errors ve quality_issues zarfı içinde data gelir. Ad, kimlik, bağlantı, albüm, sanatçı kredileri, yayın tarihi ve hassasiyeti, duration_ms, kapak, ISRC, preview_url ve popularity alanları yanıta bağlıdır. Eksikler None veya boş dizi kalır. HTTP hataları merkezi APIError olarak çağırana iletilir.

external_urls.spotify yalnızca beklenen HTTPS host, tür ve 22 karakterli kimlikle kabul edilir. Takip sorgusu atılır. Alan yoksa sadece tür ve kimliği doğrulayan spotify URI’siyle kanonik bağlantı üretilir. Çelişki varsa bağlantı boş kalır. Medya referansları otomatik açılmaz.

## Kullanım koşulları ve doğrulama

[Spotify Developer Terms](https://developer.spotify.com/terms) ve [Developer Policy](https://developer.spotify.com/policy) 16 Aralık 2026 tarihinde incelendi. Kalıcı katalog arşivi oluşturulmaz. Geçici önbellek istisnaları yalnızca sözleşmenin izin verdiği ölçüde geçerlidir. Gösterim öncesinde atıf, Spotify bağlantısı, marka, görseller ve yeniden dağıtım koşulları tekrar incelenmelidir. Spotify içeriği yapay zekâ eğitimine, model girdilerine veya kodlama asistanlarına gönderilmez. Canlı test yalnızca kontrol sonuçları ve sayaçlar üretir.

Çevrimdışı testler sentetik kimlik ve yanıt kullanır. 33 yeni testle tam koşu 1.054 geçti ve 7 atlandı. Ayrı canlı testte Interstellar, Dune (2021), Inception ve The Lord of the Rings için sanatçı ve başlıkla aday arandı. İlk üçünde yıl da kontrol edildi. Her adayın albüm parça listesi ve tekil parça detayında albüm ID, sanatçı ve iki bağlantı yerel olarak karşılaştırıldı. 13/15 deneme başarılı, 0 retry. Bağlantılar tarayıcıda açılmadı. Tekil sanatçı ve albüm detay erişimi canlı denenmedi.

```powershell
.\venv\Scripts\python.exe -m pytest tests -q -rs
$old = $env:SPOTIFY_LIVE_TEST_ENABLED
try {
    $env:SPOTIFY_LIVE_TEST_ENABLED = 'true'
    .\venv\Scripts\python.exe -m pytest tests/integration/test_spotify_live.py -m spotify_live -s -q --tb=no
} finally {
    $env:SPOTIFY_LIVE_TEST_ENABLED = $old
}
```

SPOTIFY_LIVE_TEST_ENABLED kalıcı olarak false kalır. SPOTIFY_LIVE_TEST_MAX_REQUESTS en fazla 15’tir. Yeni süreç yeni sayaç başlatır.
