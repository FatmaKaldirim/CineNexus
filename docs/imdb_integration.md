# CineNexus IMDb entegrasyonu

18 Aralık 2026 · [Beş arşivli kişisel yerel katalog, izinler ve komutlar](mongodb_load.md). Aşağıdaki iki dosyalı okuyucu ayrı olarak kullanılabilir.

IMDb, CineNexus için yapım bilgileri, kaynak kimlikleri, kullanıcı puanları ve oy sayıları sağlar. Bu aşama yalnızca yerel IMDb Basics ve Ratings arşivlerinin okunmasını ve `tconst` üzerinden birleştirilmesini kapsar. TMDb eşleştirmesi, ortak veri modeli, MongoDB yükleme ve öneri özellikleri sonraki aşamalara aittir.

## Kaynak dosyalar ve şema

| Arşiv | Sütunlar |
| --- | --- |
| `title.basics.tsv.gz` | `tconst`, `titleType`, `primaryTitle`, `originalTitle`, `isAdult`, `startYear`, `endYear`, `runtimeMinutes`, `genres` |
| `title.ratings.tsv.gz` | `tconst`, `averageRating`, `numVotes` |

Dosyalar başlıklı UTF-8 TSV verisini GZIP ile sıkıştırılmış biçimde içerir. Yerel dosyaların sütunları resmi şemayla eşleşir. `get_dataset_info()` dosya boyutunu, yerel UTC mtime değerini, sütunları ve beklenmeyen sütun adlarını verir. Yerel mtime dosya sistemi metaverisidir. İsteğe bağlı SHA-256 sonucu aynı dosya boyutu ve mtime için extractor örneğinde yeniden kullanılır. [IMDb veri seti belgeleri](https://data.imdb.com/non-commercial-datasets/)

`validate_files()` dosyayı, GZIP başlığını, UTF-8 TSV başlığını, zorunlu sütunları, yinelenen sütunları ve veri satırı varlığını denetler. Tam okuma sırasında her fiziksel satırın sütun sayısı ve UTF-8 kodlaması denetlenir. GZIP, akış sonuna erişildiğinde bütünlük kontrolünü tamamlar. Ek sütunlar metaveriye alınır ve `usecols` ile Pandas çerçevesi dışında tutulur.

## IMDbExtractor kullanımı

```python
from contextlib import closing
from etl.extract.imdb_extractor import IMDbExtractor

extractor = IMDbExtractor()
print(extractor.validate_files())
record = extractor.get_movie_by_imdb_id('tt0816692')
lookup = extractor.get_movies_by_imdb_ids(['tt0816692', 'tt1160419'])
with closing(extractor.iter_movies(genres=['Drama', 'Sci-Fi'], genre_mode='ALL', limit=50)) as chunks:
    for frame in chunks:
        process(frame)
top = extractor.get_top_rated_movies(limit=10, min_votes=100_000)
summary = extractor.last_run.as_dict()
```

| Metot | Sonuç |
| --- | --- |
| `validate_files()` ve `get_dataset_info()` | Arşiv başlıkları, şema ve dosya metaverisi |
| `inspect_dataset()` | Her arşivin sınırlı ilk örneği, tipler ve örnek işlem özeti |
| `iter_basics()` ve `iter_ratings()` | Kaynak sütunlarını koruyan tipli DataFrame akışları |
| `iter_titles()` | Yapım türü ve yetişkin durumu süzülmüş Basics akışı |
| `iter_movies()` | Basics ve Ratings birleşiminden filtrelenmiş DataFrame akışı |
| `get_movie_by_imdb_id()` | Tek kayıt veya `None` |
| `get_movies_by_imdb_ids()` | İlk istek sırasına göre kayıtlar, bulunan ve bulunamayan kimlikler, tekrar sayısı ve özet |
| `get_top_rated_movies()` | Sınırlı ve deterministik bir DataFrame |
| `record_metadata()` | Kaynak alanlarından ayrı provenance zarfı |
| `write_sample()` | Çağıranın sağladığı güvenli depoya açıkça istenen, sınırlı JSON yazımı |

Başlatıcı yalnızca yolları ve ayarları hazırlar. Varsayılan dosyalar `Config.IMDB_BASICS_FILE` ve `Config.IMDB_RATINGS_FILE` üzerinden gelir. Testler ayrı yerel yollar verebilir. Toplu sorgular kimlikleri tekilleştirir ve iki arşivi en çok birer defa tarar. Varsayılan tam tarama, istenen kimlikler için sonradan ortaya çıkan çelişkileri de kontrol eder.

## Bellek ve birleştirme

Pandas, GZIP akışından `IMDB_CHUNK_SIZE` satırlık çerçeveler okur. Sıkıştırılmamış TSV kopyası oluşturulmaz. Çerçeveler topluca bellekte tutulmaz ve filtreler ilgili aşamada uygulanır. Geçici SQLite dizini, Basics kimlik parmak izlerini ve Ratings kimlik, puan ve oy alanlarını 16 MiB sayfa önbelleği ayarıyla yönetir. Her birleştirmede yalnızca mevcut Basics parçasının puanları DataFrame'e alınır. SQLite önbelleği ayarı bütün işlemin RAM sınırı olarak yorumlanmamalıdır.

IMDb dizin anahtarı metin tipindedir. Anahtar biçimi `tt` ve onu izleyen ASCII rakamlarıdır. Başlangıç sıfırları ve uzun kimlikler korunur. Eksik ve geçersiz anahtarlar birleştirme öncesi ayrılır. Parça ölçeğinde `left` ve `validate='one_to_one'` uygulanır. Puanı bulunmayan filmler, puan veya oy filtresi seçilmediğinde sonuçta yer alır.

Özdeş tekrarlar ilk kaynak satırına indirgenir. Çelişkili tekrar, işlemde `DataValidationError` üretir. Karşılaştırma, SQLite'da saklanan iki bağımsız Pandas satır parmak izini ve ilk kaynak konumunu kullanır. Iterator daha önce parça vermişse sonraki çelişki veya okuma hatası önceki geçici çıktının tamamlanmış bir sonuç sayılmasını engeller. Tam tüketilen veya açıkça kapatılan iterator, geçici dizini temizler.

## Tipler, eksik değerler ve filtreler

Kimlik, adlar, yapım türü ve türler Pandas `string` olarak okunur. `isAdult` nullable `boolean`, yıllar `Int32`, süre ve oy sayısı `Int64`, puan `Float64` olarak döner. Yalnızca kaynak `\N` işareti okuma sırasında eksik kabul edilir. `NA`, `N/A` ve `NULL` gibi gerçek başlık metinleri korunur. Sayısal biçim hataları ve geçersiz aralıklar ayrı sayaçlara girer ve ilgili değer nullable çıktıda boş kalır.

Varsayılan seçim yetişkin olmadığı bilinen `movie` kayıtlarını alır. Yetişkin olduğu bilinen ve yetişkin durumu bilinmeyen kayıtlar ayrı sayaçlarla dışarıda bırakılır. `include_adult=True` bu kısıtı kaldırır. Yıl filtresi `startYear` üzerinde çalışır. Pozitif, dört basamaklı kaynak yılları sistem tarihinden bağımsız değerlendirilir. Bitiş yılının başlangıçtan önce gelmesi ve sıfır süre kalite bulgusu olarak sayılır ve geçerli sayısal kaynak değeri korunur.

Film türleri virgülle ayrılmış tam değerler üzerinden süzülür. `ANY` en az bir tür, `ALL` bütün istenen türler anlamına gelir. Eksik, boş, tekrarlı veya beklenmeyen türler veri kalitesi özetine girer. Kaynak `genres` metni değişmeden kalır.

IMDb puan aralığı 1–10, oy sayısı negatif olmayan tam sayıdır. Puanı olmayan kayıtlar sıralamaya alınmaz. CineNexus top-N verisi puan azalan, oy azalan ve `tconst` artan sıradadır. Her adımda yalnızca önceki en iyi N kayıt ile mevcut parçanın en iyi N kaydı karşılaştırılır. Varsayılan bin oy eşiği CineNexus tercihidir. IMDb'nin resmi Top 250 listesi kendi ölçütlerine dayanır. [IMDb puan aralığı](https://help.imdb.com/article/imdb/track-movies-tv/ratings-faq/G67Y87TFYYP6TWAV) · [IMDb ağırlıklı puanlar](https://help.imdb.com/article/imdb/track-movies-tv/weighted-average-ratings/GWT2DSBYVT2F25SK)

## Kalite, metaveri ve loglama

Özetlerde okunan satır ve parça sayısı, kaynak akışının sonuna erişim, film ve eşleşme sayısı, filtre nedenleri, kalite sorunları, çıktı sayısı, süre ve UTC başlangıç/bitiş saatleri yer alır. `basics_quality_rows` ve `ratings_quality_rows` alanları tip kontrolü yapılan kapsamı belirtir. Toplu sorgudaki ayrıntılı değer denetimleri istenen kimliklerle sınırlıdır. Kimlik ve şema hataları ile geçersiz değer, eksik değer ve şüpheli değer sayaçları ayrı tutulur. Tek kaydın birden fazla alan sorunu olabilir.

`peak_chunk_dataframe_bytes` gözlenen en büyük ham Pandas parçasının `memory_usage(deep=True)` değeridir. `temporary_index_bytes`, çalışma sonunda SQLite sayfa alanını verir. Windows yerel doğrulaması ayrıca süreç tepe çalışma kümesini ölçebildiğinde ayrı olarak raporlar. İlk örnekler ve erken durdurulmuş sonuçlar `partial` durumuyla gösterilir.

Kaynak sütunları korunur. JSON örneklerinde Pandas eksik değerleri `null` olur. Provenance zarfında kaynak, kimlik, iki dosya adı, UTC işleme zamanı, filtreler ve işlem sürümü ayrı tutulur. Ortak logger arşiv başlangıç ve bitişini, parça ilerlemesini ve kalite özetini toplu olarak verir. Arşiv, şema ve birleştirme hataları mevcut ETL hata sınıfları üzerinden bildirilir.

## Ortam ayarları

| Ayar | Varsayılan | Kullanım |
| --- | --- | --- |
| `IMDB_CHUNK_SIZE` | `100000` | Okuma parçaları |
| `IMDB_TITLE_TYPES` | `movie` | Virgülle ayrılmış yapım türleri |
| `IMDB_INCLUDE_ADULT` | `false` | Yetişkin içerik seçimi |
| `IMDB_TOP_RATED_LIMIT` | `100` | Top-N varsayılanı |
| `IMDB_MAX_LOOKUP_IDS` | `1000` | Tek toplu sorguda gönderilen kimlik sınırı |
| `IMDB_VALIDATION_SAMPLE_SIZE` | `1000` | Arşiv başına örnek satır sınırı |
| `IMDB_LOCAL_TEST_ENABLED` | `false` | Gerçek yerel arşiv doğrulamasının opt-in ayarı |

`IMDB_DATASET_URL` kaynak metaverisinde, `IMDB_MIN_VOTES` varsayılan sıralama filtresinde, `ETL_BATCH_SIZE` açıkça istenen küçük örnek yazım sınırında kullanılır. Normal sorgular bellekte çıktı üretir. Örnek yazımı için çağıran izinli kapsamı değerlendirir ve mevcut `RawJSONStore` üzerinden güvenilir hedefi açıkça verir.

## Çevrimdışı test ve gerçek arşiv doğrulaması

Sentetik arşivler `tmp_path` altında oluşturulur. Normal Pytest koşusunda IMDb yerel entegrasyonu ve TMDb canlı testi atlanır. Gerçek dosya doğrulaması küçük bir başlık örneği, dört filmin tek toplu sorgusu ve `limit=10`, `min_votes=100000` ile yapılan tam taramayı içerir.

```powershell
$env:IMDB_LOCAL_TEST_ENABLED = 'true'
try {
    & 'venv/Scripts/python.exe' -B -m pytest tests/integration/test_imdb_local.py -m imdb_local -s
} finally {
    Remove-Item Env:IMDB_LOCAL_TEST_ENABLED
}
```

Gerçek doğrulamada sıkıştırılmış arşivler yerel olarak okunur. Tam taramanın maliyeti dosya ve çakışma dizini boyutuna bağlıdır. On sonuç sınırı, top-N taramasından okunan toplam satır sayısını sınırlamaz.

Doğrulanan yerel kopyalarda `title.basics.tsv.gz` 231.650.176 bayt, `title.ratings.tsv.gz` 8.793.813 bayttı. İki tam sorgunun her biri Basics arşivinden 13.038.912 satır ve 131 parça, Ratings arşivinden 1.740.146 satır ve 18 parça okudu. Dört kimlik de eşleşti. Top-N sorgusu on benzersiz film döndürdü.

| İşlem | Ölçülen süre | Kapsam |
| --- | ---: | --- |
| İlk örneklerin incelenmesi | 0,031 sn | Arşiv başına 1.000 satır |
| Dört kimliğin toplu sorgusu | 34,97 sn | İki tam arşiv taraması |
| Top-10 | 77,05 sn | İki tam arşiv taraması, en az 100.000 oy |

Bu koşuda ham DataFrame parçasının gözlenen en yüksek boyutu 53.552.268 bayt, top-N geçici dizin alanı 642.600.960 bayt ve Pytest sürecinin Windows tepe çalışma kümesi 213.540.864 bayttı. Bu üç ölçüm farklı kaynakları ifade eder. Dizin işlem sonunda temizlendi. Gözlenen yapım türleri `movie`, `short`, `tvMovie`, `tvSeries`, `tvEpisode`, `tvMiniSeries`, `video`, `tvShort`, `tvSpecial`, `videoGame` ve `tvPilot` oldu.

## IMDb kullanım koşulları

IMDb resmi sayfası bu veri setlerini kişisel ve ticari olmayan, koşullara bağlı kullanım için yayımlar. IMDb Yardım sayfası kişisel kullanım kapsamı dışındaki veri tabanı oluşturma, yeniden yayımlama ve satış için kısıtlar ve kaynak bildirimi belirtir. Bir prototipin paylaşılması, ticari kullanım, öneri sistemi veya yapay zekâ kapsamı için ilgili lisans ayrıca değerlendirilmelidir. Bu aşamanın yerel işleme yolu geçici dizinleri kullanır. [IMDb Non-Commercial Datasets](https://data.imdb.com/non-commercial-datasets/) · [IMDb yazılım kullanım koşulları](https://help.imdb.com/article/imdb/general-information/can-i-use-imdb-data-in-my-software/G5JTRESSHJBBHTGX)
