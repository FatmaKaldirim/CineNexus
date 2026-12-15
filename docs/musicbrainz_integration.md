# MusicBrainz entegrasyonu – 3.10 başlangıcı

MusicBrainzClient.search(entity, text, artist=None, limit=10, offset=0) tek sayfa döndürür. Artist, limit ve offset anahtar sözcükle verilir. iter_results aynı aramanın sayfalarını maximum sınırına kadar dolaşır. lookup(entity, identifier) bir MBID ile detay alır. Desteklenen türler artist, recording, release-group ve release olarak ayrılır. Bir baskının media içindeki track bilgilerini bağımsız recording ile karıştırmayın.

```python
from etl.extract.musicbrainz_extractor import MusicBrainzExtractor

with MusicBrainzExtractor() as source:
    results = source.extract_candidates("release", "Dune", artist="Hans Zimmer", maximum=5)
    for candidate in results["data"]["candidates"]:
        print(candidate["id"], candidate["title"])
```

extract_entity(entity, identifier) ve extract_release(identifier) kaynak zarfı döndürür. Sonuç sırası film eşleşmesini kanıtlamaz. Eksik başlık, kredi ve medya işaretlenir. Arama sırasında hata olursa alınan adaylar partial_success ile korunur.

MUSICBRAINZ_BASE_URL sabittir. MUSICBRAINZ_USER_AGENT uygulama/sürüm ve parantez içinde ulaşılabilir proje adresi gerektirir. Yerel ayarda herkese açık proje adresi kullanılır. MUSICBRAINZ_MAX_HTTP_ATTEMPTS varsayılan 30, süreç içi ortak hız saniyede bir istektir. Tekrarlar aynı bütçeyi tüketir. Süreçler arası hız koordinasyonu yoktur.

Normal test için venv Python ile -m pytest tests çalıştırılır. Canlı test yalnızca MUSICBRAINZ_LIVE_TEST_ENABLED=true ve -m musicbrainz_live ile açılır. Dört denemelik sınır içinde 16 Aralık 2026 tarihinde iki başarılı GET ile beş Dune adayı ve bir baskı detayı alındı. Ses veya görsel indirilmedi. Yanıtlar bellekte işlendi.

[API](https://musicbrainz.org/doc/MusicBrainz_API), [arama](https://musicbrainz.org/doc/MusicBrainz_API/Search), [hız sınırı](https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting) ve [lisans](https://musicbrainz.org/doc/MusicBrainz_Database/License) belgeleri 16 Aralık 2026 tarihinde incelendi. Çekirdek ve tamamlayıcı verilerin yeniden kullanım koşulları ayrı değerlendirilmelidir.
