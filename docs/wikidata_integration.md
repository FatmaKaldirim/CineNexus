# CineNexus 3.9 – Wikidata entegrasyonu

## Kullanım

```python
from etl.clients.wikidata_client import WikidataClient
from etl.extract.wikidata_extractor import WikidataExtractor

with WikidataClient(max_http_attempts=8) as client:
    with WikidataExtractor(client) as source:
        search = source.extract_by_imdb_id("tt1160419", maximum=5)
        batch = source.extract_entities(search["data"]["candidates"], profile="standard")
```

WikidataClient(*, session=None, rate_limiter=None, retry_policy=None, max_http_attempts=None) BaseClient ile HTTPS GET kullanır. WIKIDATA_BASE_URL kaynak köküdür. Tek ağ hedefi WIKIDATA_SPARQL_URL (https://query.wikidata.org/sparql) olur. Requests query ve format=json parametrelerini kodlar. Accept değeri application/sparql-results+json olur. Oturum başlıkları temizlenir. Yönlendirme izlenmez. Dışarıdan sağlanan istemci ve oturumu sahipleri kapatır.

## Sorgular

Sabit SELECT şablonları doğrulanmış QID, özellik, dil ve sınır kabul eder. Serbest SPARQL, federasyon ve güncelleme kapalıdır. Sonuçta rows, quality_issues ve truncated bulunur. Terimler dil ve veri tipiyle korunur.

| Metot | Şablon veya kapsam |
|---|---|
| find_by_imdb_id(imdb_id, maximum=None) | ?item wdt:P345 "tt1160419" biçiminde film sorgusu |
| find_by_tmdb_movie_id(tmdb_id, maximum=None) | Pozitif tam sayıdan P4947 metin değeri |
| get_based_on(item, maximum=None) | wd:Q60834962 wdt:P144 ?item |
| get_adaptations(work_qid, maximum=None) | ?item wdt:P144 wd:Q190192 |
| get_labels(ids, language_order=None) | VALUES ve rdfs:label, LANG filtresi |
| get_entity(item, props=STANDARD), get_entities(ids, props=STANDARD) | VALUES ile doğrudan özellikler |
| get_statements(ids, props) | Beyan URI’si, rank, değer, niteleyici ve referanslar |

WikidataExtractor(client=None) aynı aramalar için extract_by_imdb_id, extract_by_tmdb_movie_id, extract_based_on ve extract_adaptations sunar. data.candidates sıfır veya çok sayıda QID içerebilir. İlk aday otomatik seçilmez. extract_entity(item, **options), extract_movie ve extract_book aynı işlemi yapar. Tür bilgisi kaynaktan gelir. extract_entities(qids, max_entities=100, *, profile=..., props=None, language_order=None) records ve summary verir. Aynı çağrıdaki tekrarlanan QID bir kez işlenir. Ayrı çağrılar arasında yanıt tutulmaz.

- basic alanları P31 tür, P345 IMDb, P4947 TMDb film, P648 Open Library ve P675 Google Books kimlikleridir.
- standard bunlara P144 dayanak, P57 yönetmen, P161 oyuncu, P86 besteci, P58 senarist, P50 yazar, P577 yayın tarihi ve P136 tür ekler.
- full ayrıca P2130 sermaye maliyeti, P2142 gişe, P166 ödül, P1411 adaylık, P212 ISBN-13 ve P957 ISBN-10 bilgilerini ister. P2130 otomatik film bütçesine çevrilmez.
- custom için örneğin props=("P144", "P577") verilir. full ve custom ayrıca ayrıntılı beyan sorgusu çalıştırır.

wdt doğrudan seçilmiş değerleri verir. p, ps ve psv ile alınan beyanlar URI bazında tutulur. Rank korunur. Niteleyiciler P585, P17, P1545 ve referans URI’leri ayrı dizilerde toplanır. Tüm niteleyiciler ve referans içerikleri alınmaz. Çözülemeyen değerlerde bilinmiyor ve açıkça yok ayrımı varsayılmaz. Tarih hassasiyeti, takvim, miktar, birim ve sınırlar kaynak biçiminde korunur. Hassasiyet 9 yalnızca yılı gösterir.

## Kalite ve sınırlar

Zarf source, source_id, entity_type, fetched_at (UTC), extraction_profile, endpoint_category, query_type, requested_languages, requested_limits, status, data, quality_issues, errors ve truncated alanlarını taşır. Tercih sırası tr,en şeklindedir. QID yalnızca display_label yedeğidir. missing_label, multiple_external_ids ve check_date_precision inceleme işaretleridir. Sonuç gelmemesi öğenin bulunmadığını kanıtlamaz. P144 hedefinin kitap olduğu varsayılmaz.

Sorgular sıralı ve LIMIT ile sınırlıdır. Bir ek satır kesilmeyi saptar. Otomatik devam sayfası alınmaz. Çok değerli büyük gruplarda satır sınırı bütün grubu partial_success veya failed yapabilir. Daha küçük gruplar ve özellik seçimleri kullanılabilir. Özet süre, girdi ve sonuç sayıları, tekrarlar, P144 sayısı, hata, kalan bütçe ve HTTP sayaçlarını içerir.

| WIKIDATA_ sonrası ayar | Yerel değer |
|---|---|
| USER_AGENT | CineNexus/1.0 ve parantez içinde onaylı proje adresi. Şablondaki yalın değer istemci için yetersizdir. |
| REQUESTS_PER_SECOND | 1 |
| DEFAULT_LANGUAGES | tr,en |
| DEFAULT_EXTRACTION_PROFILE | standard |
| BATCH_SIZE | 10 |
| MAX_RESULTS | 50 satır |
| MAX_HTTP_ATTEMPTS_PER_RUN | 50 |
| LIVE_TEST_ENABLED | false |
| LIVE_TEST_MAX_REQUESTS | 10 |

Ortak hız sınırlayıcı ve BaseClient zaman aşımı kullanılır. 502 için merkezi retry ve Retry-After uygulanır. 429 ve 503 geldiğinde bekleme önerisi saklanıp istemci durdurulur. 401, 403, zaman aşımı ve taşıma hatalarında yeni gönderim yapılmaz. 400, 404, 414 ve 500 yinelenmez. Kamu hizmetinin belgelenen sınırları sorgu başına 60 saniye, istemci başına 60 saniyede 60 saniye işlem süresi ve dakikada 30 hatalı sorgudur. Bunlar değişebilir. Yerel hız ayarı sunucu kotasını garanti etmez.

## Testler

```powershell
.\venv\Scripts\python.exe -m pytest tests -v -rs
.\venv\Scripts\python.exe -m compileall etl tests
.\venv\Scripts\python.exe -m pip check
git diff --check
```

Canlı doğrulamada kullanılan komut aşağıdadır. Her yeni süreç bağımsız sayaç açar. Aynı görevde yeniden koşulacaksa kullanılan denemeleri çıkarıp kalan sınırı süreçte ayarlamak gerekir. Bu görevde tek koşuda 7/10 kullanıldı.

```powershell
$old = $env:WIKIDATA_LIVE_TEST_ENABLED
try {
    $env:WIKIDATA_LIVE_TEST_ENABLED = 'true'
    .\venv\Scripts\python.exe -m pytest tests/integration/test_wikidata_live.py -m wikidata_live -s -q --tb=no
} finally {
    $env:WIKIDATA_LIVE_TEST_ENABLED = $old
}
```

tt1160419 için Q60834962 bulundu. P144 hedefi Q190192 ve ters sorgu doğrulandı. Filmde Türkçe, eserde Türkçe ve İngilizce etiket geldi. Ham yanıt veya medya dosyası kaydedilmedi. Wikidata yapılandırılmış verileri CC0 kapsamındadır. Bağlantılı görseller ve diğer sitelerin içeriği ayrı lisans incelemesi gerektirir. İzlenebilirlik için kaynak ve QID korunur.

## Resmî belgeler

15 Aralık 2026 tarihinde [veri erişimi](https://www.wikidata.org/wiki/Wikidata:Data_access), [WDQS](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service), [hizmet sınırları](https://www.mediawiki.org/wiki/Wikidata_Query_Service/Implementation#Query_limits), [User-Agent politikası](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy), [RDF](https://www.mediawiki.org/wiki/Wikibase/Indexing/RDF_Dump_Format), [Wikibase JSON](https://www.mediawiki.org/wiki/Wikibase/DataModel/JSON), [SELECT sonuç biçimi](https://www.w3.org/TR/sparql11-results-json/) ve [lisans](https://www.wikidata.org/wiki/Wikidata:Licensing) incelendi.
