# CineNexus hata yönetimi ve loglama

## Hata sözleşmesi

Yapılandırma hataları `ConfigurationError` ile bildirilir. API hata tipleri `APIError` altında birleşir. `APIError`, Requests kullanan çağıranlar için `RequestException` taban tipini korur.

```text
CineNexusError
├── ConfigurationError
├── APIError
│   ├── APIConnectionError
│   ├── APITimeoutError
│   ├── APIHTTPError
│   │   ├── APIBadRequestError
│   │   ├── APIAuthenticationError
│   │   ├── APIAuthorizationError
│   │   ├── APIResourceNotFoundError
│   │   ├── APIRateLimitError
│   │   └── APIServerError
│   ├── APIResponseError
│   │   └── APIInvalidJSONError
│   ├── APIRetryExhaustedError
│   └── APIUnsafeURLError
├── ETLError
│   ├── ExtractionError
│   ├── TransformationError
│   ├── DataValidationError
│   ├── DataMatchingError
│   └── LoadError
└── DatabaseError
```

| Durum | Hata türü | Yeniden denemeye uygun |
| --- | --- | --- |
| 400 | `APIBadRequestError` | Hayır |
| 401 | `APIAuthenticationError` | Hayır |
| 403 | `APIAuthorizationError` | Hayır |
| 404 | `APIResourceNotFoundError` | Hayır |
| 408 | `APIHTTPError` | Evet |
| 422 | `APIHTTPError` | Hayır |
| 429 | `APIRateLimitError` | Evet |
| 500, 502, 503, 504 | `APIServerError` | Evet |
| Diğer 5xx | `APIServerError` | Hayır |
| 3xx ve diğer 2xx dışı durumlar | `APIHTTPError` | Hayır |

`BaseClient` 2xx yanıtları `requests.Response` olarak döndürür. 3xx durumları hata olarak bildirir ve `Location` adresini izlemez. TLS doğrulaması etkindir. TLS ve proxy hataları kalıcı bağlantı hatası olarak sınıflandırılır. Diğer Requests bağlantı hataları ile bağlantı ve okuma zaman aşımları yeniden deneme politikasına girebilir. Geçersiz URL, kimlik doğrulama, yapılandırma ve JSON hataları doğrudan bildirilir.

`status_code`, `source_name`, `method`, `endpoint`, `error_code`, `retryable`, `retry_after`, `attempt`, `max_attempts` ve `original_error_type` alanları tanı koymak için kullanılabilir. `endpoint`, yol bileşenlerinin maskelenmiş biçimidir. `APIHTTPError` aynı zamanda `requests.HTTPError` olarak yakalanabilir ve `response.status_code` yalnızca güvenli durum bilgisi taşır. Bağlantı ve zaman aşımı hataları ilgili Requests taban sınıflarını korur. Önceden tam Requests alt tipini kontrol eden çağıranlar `original_error_type` alanını, JSON ayrıştırma hatası için `APIInvalidJSONError` sınıfını kullanabilir. `APIRetryExhaustedError.last_error` son sınıflandırılmış hatayı taşır.

## Yeniden deneme

`MAX_RETRIES` ilk isteğe ek deneme sayısıdır. Varsayılan `3` ile toplam en fazla dört HTTP denemesi yapılır. GET ve HEAD uygun hatalarda varsayılan olarak yeniden denenir. `retry=False` çağrı başına yeniden denemeyi kapatır. POST gibi diğer metotlarda `retry=True` yalnızca işlemin tekrarlanması güvenliyse kullanılmalıdır. Açık izin verilen çağrıda gövde tekrar gönderilebilir olmalıdır. Akış ve dosya gövdelerinde varsayılan otomatik tekrar da kapalıdır.

`RETRY_DELAY * 2 ** retry_index` formülünde indeks sıfırdan başlar. Varsayılan taban gecikmeyle, jitter ve sunucu bekleme süresi devre dışıyken gecikmeler 2, 4 ve 8 saniyedir. Son hatadan sonra uyku çağrısı yapılmaz. Jitter etkinken `[0, RETRY_JITTER_MAX]` aralığından ek süre seçilir. Sonuç `MAX_RETRY_DELAY` ile sınırlandırılır.

`Retry-After` saniye değeri veya UTC HTTP tarihi olarak okunur. Geçmiş tarih sıfır saniye kabul edilir. Eksik veya geçersiz değerlerde normal backoff uygulanır. Geçerli bir alt sınır varsa normal gecikme ile bu değerin büyüğü alınır ve jitter bu değere eklenir. Sunucunun istediği süre `MAX_RETRY_DELAY` değerini aşarsa çağrı `APIRetryExhaustedError(deferred=True)` ile biter. Çağıran `retry_after` alanından sonraki planlama için süreyi alabilir.

Session üzerindeki standart `HTTPAdapter` için `max_retries=0` gerekir. Bu kontrol, adaptör retry mekanizmasının istemci bütçesini katlamasını önler. Özel adaptörler, Session hook'ları ve kimlik doğrulama geri çağrıları aynı tek retry katmanı sözleşmesine uymalıdır.

## Süreç içi hız sınırlama

```python
from etl.clients.base_client import BaseClient
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy

limiter = RateLimiter(requests_per_second=1)
policy = RetryPolicy(max_retries=2, max_delay=30)

with BaseClient(
    "https://example.test/api",
    source_name="Example",
    rate_limiter=limiter,
    retry_policy=policy,
) as client:
    response = client.get("/items", params={"page": 1})
```

`RateLimiter` ilk isteğe beklemeden izin verir. `requests_per_second` ve `minimum_interval` birlikte verildiğinde büyük aralık uygulanır. İlk istek dahil her deneme aynı limiter'dan bir zaman aralığı alır. Varsayılan `rate_limiter=None` ile sınırlama kapalıdır. Aynı kaynağın ayrı Session kullanan istemcileri tek limiter örneğini paylaşabilir. Sayaç, monoton saat ve süreç içi kilit kullanır. Her bağımsız süreç kendi sayaçlarını tutar.

MusicBrainz için belgelenen saniyede bir istek sınırı, ilgili istemci oluşturulurken `RateLimiter(requests_per_second=1)` ile uygulanabilir. `MUSICBRAINZ_USER_AGENT` için proje iletişim bilgisinin doğrulanması entegrasyon aşamasında açık görevdir.

## Log kullanımı ve güvenlik

Uygulamanın giriş noktasında bir kez `setup_logging()` çağır. Bu çağrı ETL logger ağacını yapılandırır. `get_logger()` dosya açmadan logger'a erişim sağlar. Yapılandırma tekrarlanırsa aynı handler'lar yeniden eklenmez. İşlem bitiminde `shutdown_logging()` dosya tanıtıcılarını kapatır.

```python
from etl.utils.logger import get_logger, setup_logging, shutdown_logging

setup_logging()
try:
    logger = get_logger("etl.example")
    logger.info(
        "Kaynak işlemi başladı.",
        extra={"source": "Example", "operation": "extract"},
    )
finally:
    shutdown_logging()
```

Log biçimi UTC zaman damgası, seviye, logger adı, kaynak, işlem ve mesaj içerir. Başarılı HTTP denemeleri `INFO`, planlanan beklemeler `WARNING`, nihai hatalar `ERROR` seviyesinde kaydedilir. Dosya `Config.LOG_FILE` üzerinden seçilir ve varsayılan olarak UTF-8 biçiminde `logs/cinenexus.log` konumundadır. Varsayılan rotasyon sınırı 5 MiB ve yedek sayısı beştir. Yedek sayısı sıfırsa eşik aşıldığında etkin dosya yenilenir.

HTTP loglarında yol bileşenlerinin maskelenmiş biçimi kullanılır. Sorgular, başlıklar ve gövdeler istemci tarafından loga aktarılmaz. Konsol ve dosya handler'ları ayrıca yapılandırılmış alanları, URL kodlu gizli alanları, kimlik doğrulama başlıklarını ve URI kimlik bilgilerini `[REDACTED]` olarak maskeler. Traceback gövdesi yerine istisna sınıfı yazılır. Maskeleme tanınabilir gizli alanlar için ikinci bir korumadır. Çağıranlar serbest metin mesajlarına ham token, anahtar veya gövde eklememelidir. Harici kütüphanelere veya uygulamaya ait ayrı log handler'larının ayarları kendi sahipleri tarafından yönetilir.

## Ortam ayarları

| Değişken | Varsayılan | İşlev |
| --- | --- | --- |
| `MAX_RETRY_DELAY` | `60` | İzin verilen bekleme üst sınırı, saniye |
| `RETRY_JITTER` | `true` | Jitter kullanımı |
| `RETRY_JITTER_MAX` | `1.0` | Eklenecek rastgele sürenin üst sınırı, saniye |
| `LOG_MAX_BYTES` | `5242880` | Dosya rotasyonu eşiği, bayt |
| `LOG_BACKUP_COUNT` | `5` | Döndürülmüş dosya sayısı |
| `LOG_TO_CONSOLE` | `true` | Konsol çıktısı |
| `LOG_TO_FILE` | `true` | Dosya çıktısı |

`REQUEST_TIMEOUT`, `MAX_RETRIES`, `RETRY_DELAY` ve `LOG_LEVEL` ayarları da kullanılmaya devam eder. İki ortam dosyası Open Library, Google Books ve MusicBrainz için belgelenen genel URL ve User-Agent değişkenlerini içerir.

## Çevrimdışı doğrulama

Testler HTTP adaptörlerini veya Session çağrılarını taklit eder. Uyku, monoton saat ve jitter sentetik olarak denetlenir. Log rotasyonu geçici dizinlerde çalıştırılır ve Windows dosya tanıtıcıları test sonunda kapatılır.

```powershell
$env:PYTHON_DOTENV_DISABLED = "1"
& "venv/Scripts/python.exe" -m pytest tests/ -v
& "venv/Scripts/python.exe" -m compileall etl tests
& "venv/Scripts/python.exe" -m pip check
```

Hız sınırlama ve log rotasyonu süreç yerelidir. Birden fazla süreç ortak bir dosyaya yazacaksa log dosyalarının ayrılması veya süreçler arası log toplama gerekir. Requests zaman aşımı bağlantı ve okumaya uygulanır. Retry bütçesi toplam HTTP girişimi sayısını ve planlanan retry beklemelerini sınırlar.
