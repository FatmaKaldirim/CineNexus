# MusicBrainz entegrasyonu – 3.10

MusicBrainzClient.search(entity, text, artist=None, limit=10, offset=0) tek sayfa döndürür. Artist, limit ve offset anahtar sözcükle verilir. iter_results aynı aramanın sayfalarını maximum sınırına kadar dolaşır. lookup(entity, identifier) bir MBID ile detay alır. Desteklenen türler artist, recording, release-group ve release olarak ayrılır. Bir baskının media içindeki track bilgilerini bağımsız recording ile karıştırmayın.

```python
from etl.extract.musicbrainz_extractor import MusicBrainzExtractor

with MusicBrainzExtractor() as source:
    results = source.extract_candidates("release", "Dune", artist="Hans Zimmer", maximum=5)
    for candidate in results["data"]["candidates"]:
        print(candidate["id"], candidate["title"])
```

extract_entity(entity, identifier) ve extract_release(identifier) kaynak zarfı döndürür. Sonuç sırası film eşleşmesini kanıtlamaz. Eksik başlık, kredi ve medya işaretlenir. Arama sırasında hata olursa alınan adaylar partial_success ile korunur.

## Toplu MBID sorgulaması

`MusicBrainzExtractor.extract_entities(entity, identifiers, *, maximum=100, max_http_attempts=None)` aynı varlık türündeki MBID’leri giriş sırasıyla tekil `lookup` çağrılarına işler. İlk görülen geçerli MBID kullanılır. Yinelenen MBID’ler atlanır ve sayılır. Geçersiz girdiler `source_id=None` ve `invalid_input` hatası taşıyan zarflarda sayılır. Bu zarflar HTTP isteği oluşturmaz.

`maximum` 1–500 arasındadır ve başarısız zarflar dahil döndürülen kayıt sayısını sınırlar. Toplama ilk 1.000 girdiyi değerlendirir ve gerekirse kesilmeyi saptamak için bir girdi daha okur. İsteğe bağlı `max_http_attempts` 1–500 arasındadır. İstemcinin kalan bütçesi üst sınır olarak geçerlidir. İlk gönderim ve her retry aynı bütçeden düşer. Bütçe dolduğunda gönderimler durur. `request_budget()` aynı istemcideki toplu çalışmaları sıralar ve kapsam bitince geçici sınırı kaldırır.

`release_mbids` daha önce elde edilmiş baskı kimliklerinden oluşur.

```python
with MusicBrainzExtractor() as source:
    batch = source.extract_entities(
        "release", release_mbids, maximum=20, max_http_attempts=10
    )
    records = batch["records"]
    summary = batch["summary"]
```

`records` içindeki her zarfta 1 tabanlı `input_position` bulunur. Hatalı tekil yanıtlar daha önce toplanan başarılı zarfları etkilemez. `summary` benzersiz çalışma kimliğini, UTC başlangıç ve bitişi, monoton ölçülen süreyi, başarı ve hata sayılarını, geçersiz ve yinelenen MBID sayılarını, çalışmaya ait HTTP deneme ve retry sayılarını ve kalite bulgularını içerir. Kalite sayaçları bir bulgunun görüldüğü kayıt sayısını gösterir. Tamamlanan çalışma `success`, başarılı kayıtla birlikte hata veya kesilme `partial_success`, başarılı kaydı olmayan hata veya kesilme `failed` durumunu alır.

| `stop_reason` | Anlamı |
| --- | --- |
| `None` | Girdi işlendi. Tekil kayıt hataları özet sayaçlarında görülebilir. |
| `record_limit` | Yeni bir zarf için kayıt sınırına ulaşıldı. |
| `input_limit` | Girdi tarama sınırına ulaşıldı. |
| `budget` | Bekleyen geçerli MBID için HTTP deneme bütçesi tükendi. |
| `stopped` | MusicBrainz istemcisi önceki 401, 403, 429 veya 503 yanıtı sonrası isteklere kapandı. |

## Veri kalitesi

Tekil detay ve toplu sorgu aynı denetimleri kullanır. Kabul edilen kaynak JSON’u `data` içinde olduğu gibi kalır. Kalite bulguları `quality_issues` alanına eklenir. Denetimler MBID’leri, başlık ve adları, sanatçı kredilerini ve içindeki sanatçıları, baskı grubunu, ilişkili baskıları, medyayı, parçaları, kayıtları ve bunların sürelerini kapsar. Bir baskının, baskı grubunun, parçanın ve kaydın kimliği ayrı alanlarda kalır. [MusicBrainz API](https://musicbrainz.org/doc/MusicBrainz_API) · [MusicBrainz veri şeması](https://musicbrainz.org/doc/MusicBrainz_Database/Schema)

Baskının `date` alanı ile baskı grubu ve kaydın `first-release-date` alanı takvim geçerliliği açısından kontrol edilir. Yalnızca yıl veya ay hassasiyeti içeren kaynak değerleri işaretlenir ve aynen korunur. Beklenmeyen iç nesne ya da liste yapısı ayrı kalite kodu üretir. Bozuk JSON, beklenmeyen üst yanıt yapısı veya istenen MBID ile uyuşmayan yanıt güvenli hata koduyla reddedilir. Arama sırasında hatalı aday görülürse daha önce kabul edilen adaylar korunur.

## Erişim ve doğrulama

MUSICBRAINZ_BASE_URL sabittir. MUSICBRAINZ_USER_AGENT uygulama/sürüm ve parantez içinde ulaşılabilir proje adresi gerektirir. Yerel ayarda herkese açık proje adresi kullanılır. MUSICBRAINZ_MAX_HTTP_ATTEMPTS varsayılan 30, süreç içi ortak hız saniyede bir istektir. Tekrarlar aynı bütçeyi tüketir. Süreçler arası hız koordinasyonu yoktur.

Normal test için venv Python ile -m pytest tests çalıştırılır. Canlı test yalnızca MUSICBRAINZ_LIVE_TEST_ENABLED=true ve -m musicbrainz_live ile açılır. Dört denemelik sınır içinde 16 Aralık 2026 tarihinde iki başarılı GET ile beş Dune adayı ve bir baskı detayı alındı. Ses veya görsel indirilmedi. Yanıtlar bellekte işlendi.

16 Aralık 2026 kapanışında MusicBrainz test dosyasına 47 vaka eklendi ve dosyadaki 61 test geçti. Tam koşu ve DNS ile soket erişimi engellenen tekrar 1.021 başarılı, 0 başarısız ve 6 atlanan test verdi. `compileall`, `pip check` ve Git kontrolleri geçti. Canlı kanıt önceki iki GET ile sınırlı kaldı.

[API](https://musicbrainz.org/doc/MusicBrainz_API), [arama](https://musicbrainz.org/doc/MusicBrainz_API/Search), [hız sınırı](https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting) ve [lisans](https://musicbrainz.org/doc/MusicBrainz_Database/License) belgeleri 16 Aralık 2026 tarihinde incelendi. Çekirdek ve tamamlayıcı verilerin yeniden kullanım koşulları ayrı değerlendirilmelidir.
