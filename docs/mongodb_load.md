# Aşama 5 — Yerel MongoDB yükleme ve ETL kullanımı

18 Aralık 2026 · [Koleksiyonlar](mongodb_collections.md) · [Şema](mongodb_schema.md) · [Görev](current_task.md) · [Durum](progress.md)

## Gerçek katalog · 18 Aralık 2026

Kişisel yerel katalogda 25.000 film, 112.429 kişi ve 266.595 film görevi var. 102.521 oyuncu ve 11.593 yönetmen arasında iki rolü de üstlenen kişiler bulunuyor. Veritabanındaki 2.467 edebî eser 2.865 filmle, 2.856 film müziği albümü 2.552 filmle ilişkilendirildi. 393 filmde iki ilişki birden var. 19.976 filmde ikisi de yok. Bu eksiklik filmin kabulünü etkilemez.

```powershell
# Proje kökü, Python 3.12, yalnızca yerel cinenexus
.\venv\Scripts\python.exe -m etl.pipeline --setup
.\venv\Scripts\python.exe -m etl.pipeline --fetch-imdb
.\venv\Scripts\python.exe -m etl.pipeline --refresh-links
.\venv\Scripts\python.exe -m etl.pipeline --bulk --limit 100
.\venv\Scripts\python.exe -m etl.pipeline --bulk --limit 25000 --write
.\venv\Scripts\python.exe -m etl.pipeline --bulk --limit 25000 --write --resume
.\venv\Scripts\python.exe -m etl.pipeline --check
```

- Bu bilgisayarda kurulum ve yükleme yapıldı. Günlük kullanımda sunucuları başlatmak yeterli. Kataloğu incelemek için yalnız `--check` çalıştırılabilir.
- `--setup` eski kişi doğrulayıcısının yalnızca bilinen sürümünü genişletir. Koleksiyonda TMDb numarası olmayan kişiler için kısmi benzersiz indeks oluşturur. Yeni indeks doğrulandıktan sonra eski zorunlu indeksi kaldırır. Katalog veya kullanıcı belgesi silmez.
- `--fetch-imdb` ağ kullanır. [Resmî dosyalardan](https://developer.imdb.com/non-commercial-datasets/) eksik olanları indirir. Her dosya için bir HTTPS isteği yapar. Boyut, başlık ve gzip doğrulaması geçmeden dosya yayımlanmaz. Mevcut dosyaları yenilemez. Bu çalışmada yerel Basics ve Ratings ile yeni Crew, Principals ve Name Basics dosyaları birlikte kullanıldı. Aynı tarihe ait oldukları varsayılmamalı.
- `--refresh-links` isteğe bağlıdır. Yerel kişilerin Wikidata kimliklerini okuyarak P345 eşleşmelerini ve P144/P31, P50, P406 bağlantılarını WDQS üzerinden alır. İletişim bilgili User-Agent gerekir. Film başına çağrı yapmaz. Eser ve albüm sorguları ayrı ayrı en fazla 18.000 satır kabul eder. Kesilmiş ya da bozuk sayfa ilgili eski dosyanın yerine yazılmaz. Önceden indirilmiş yerel verileri kullanmak için bu adımı atla.
- `--bulk` çevrimdışı çalışır. Yazma bayrağı olmadan MongoDB'ye bağlanmaz. Yerel işlem önbelleği oluşturabilir. Önizleme sayıları parti bazındadır, paylaşılan kişi veya eserler partiler arasında tekrar sayılabilir. Kesin toplamlar `--check` ile okunur. Varsayılan 25.000, yapılandırılmış üst sınır 100.000 filmdir. Daha küçük bir limit önceki kayıtları silmez.
- [Seçici](../etl/extract/imdb_catalogue.py) yalnız puanlı, yetişkin işareti 0 olan `movie` kayıtlarını alır. Başlangıç havuzu en az 25.000 filmdir. Oy sayısına göre seçimde albüm kimliği doğrulanmış adaylara 20.000 puanlık öncelik verilir. Bu ağırlık veritabanına yazılmaz. Son sıra gerçek oy sayısı ve IMDb kimliğiyle belirlenir. Seçim IMDb'nin tamamını temsil etmez.
- Anahtarlar filmde tconst, kişide nconst. Oyuncular yalnız `actor` ve `actress` satırlarından, yönetmenler Crew dosyasından gelir. Aynı kişinin bir filmdeki farklı karakterleri aynı oyunculuk kaydında korunur. Oyunculuk ve yönetmenlik iki ayrı görevdir. Başlık veya kişi adı benzerliğiyle birleştirme yapılmaz. Mevcut Türkçe Wikidata başlıkları korunur.
- [Eşleştirici](../etl/extract/catalogue_links.py) her iki yönde tekil film kimliği arar. Edebî eser için P144 ve P31=Q7725634, albüm için P406 gerekir. Eser türü romanla sınırlı değildir. İngilizce etiket şartı ve kaynak kapsamı nedeniyle tüm uyarlamalar bulunmayabilir. Albüm kaydı oynatılabilir müzik, baskı veya parça anlamına gelmez.
- [Yükleyici](../etl/load/bulk.py) 250 filmlik partilerle ve BSON doğrulaması ile çalışır. Tamamlanan partinin imzası `etl_logs` içine yazılır. Aynı dosya boyutları, değişiklik zamanları, albüm seçimi ve Wikidata gözlem zamanlarıyla `--resume` tamamlanan partileri atlar. Yarım kalan partiler aynı kimliklerle tekrar işlenir. Elle değiştirilmiş veya eksik kayıtları yeniden kontrol etmek için `--resume` olmadan çalıştır. Eksilen kaynak satırları otomatik silinmez. Aynı anda bir yükleyici çalıştır.
- [Denetim](../etl/load/mongodb_audit.py) 51 yönetilen indeksin 32 benzersiz anahtarını, şemaları ve 549.744 referansı doğruladı. 0 kopuk referans, 0 geçersiz belge. 25.000 filmin tümünü yeniden işleme ve devam denemelerinde ekleme ve güncelleme yok.

### Kalıcı saklama kapsamı

[IMDb kullanım koşulları](https://help.imdb.com/article/imdb/general-information/can-i-use-imdb-data-in-my-software/G5JTRESSHJBBHTGX) kapsamında bu yükleme yalnız bireysel, kişisel, ticari olmayan yerel kullanım içindir. MongoDB dökümü, arşivler ve türetilmiş veriler Git'e eklenmez veya yayımlanmaz. Sunucular loopback üzerinde kalır. Dış yayın, çok kullanıcılı paylaşım ve ticari kullanım için ayrı lisans değerlendirmesi gerekir.

Information courtesy of IMDb (https://www.imdb.com). Used with permission.

[Wikidata'nın yapılandırılmış verileri](https://www.wikidata.org/wiki/Wikidata:Licensing) CC0 kapsamında kullanıldı. TMDb, Spotify, Google Books, Open Library ve MusicBrainz API yanıtları bu toplu akışta saklanmaz. Kitap kapakları, film afişleri, müzik dosyaları ve yayın platformu teklifleri indirilmedi. Depodaki üç filme ait mevcut editoryal görseller korundu.

## Hızlı kontrol

PowerShell'de CineNexus proje kökünden çalıştır. Bu komut yalnızca yerel MongoDB'yi okur.

```powershell
.\venv\Scripts\python.exe -m etl.pipeline --check
```

Compass'ta **CineNexus Local → Refresh → cinenexus → movies → Documents** yolunu izle. Aşağıdaki filtre Dune kaydını bulur.

```json
{"wikidata_id":"Q60834962"}
```

Film belgesinin `_id` değerini kopyala. `movie_credits`, `movie_book_relations` ve `movie_soundtrack_relations` koleksiyonlarında `movie_id` alanı bu değere bağlanır. Dış kimlik olan `tmdb_id` bir sayıdır. İç referans MongoDB ObjectId tipindedir.

## Yardımcı komutlar ve sınırlı canlı karşılaştırma

| Amaç | Proje kökünde çalıştırılacak komut | Etki |
|---|---|---|
| Kurulum | `.\venv\Scripts\python.exe -m etl.pipeline --setup` | Eksik koleksiyon, doğrulayıcı ve indeksleri ekler. Mevcut kurulumda yinelenebilir. |
| Durum | `.\venv\Scripts\python.exe -m etl.pipeline --check` | Şema, indeks, belge ve referansları denetler. Kaynak API çağrısı yapmaz. |
| Yazmasız örnek | `.\venv\Scripts\python.exe -m etl.pipeline --live --limit 1` | İki canlı kaynak ve yerel IMDb arşivi ile bellekte bir film işler. MongoDB'ye bağlanmaz. |
| Tam örnek | `.\venv\Scripts\python.exe -m etl.pipeline --live --write` | Üç filmlik örneği doğrular, izinli alanları yazar ve yerel denetimi çalıştırır. |
| Belirli film | `.\venv\Scripts\python.exe -m etl.pipeline --live --movie 438631:Q60834962 --write` | TMDb ve Wikidata kimliklerini karşılaştırır. Her çift tekil olmalıdır. Yerel kimlik ve HTTP bütçeleri geçerlidir. |

Eylem seçilmezse bağlantı kurulmaz. Katalog yazımı için `--bulk` veya `--live` ile `--write` gerekir. `--limit` ve `--movie` aynı anda kullanılmaz. Çıktı tek JSON özetidir. Başarı kodu 0, işlem hatası 1, geçersiz komut 2. Zamanlayıcı ve arka plan hizmeti kurulmadı. Otomasyon bir komutla başlar, bitince kapanır.

## Canlı karşılaştırma profilinin bağımlılıkları ve izinleri

- Projenin Python 3.12 sanal ortamı, PyMongo, yerel MongoDB hizmeti, `MONGO_URI` ve `MONGO_DB_NAME` kullanılır. Yerel profil yalnızca 127.0.0.1 veya localhost üzerinde 27017 portunu ve cinenexus adını kabul eder. Uzak, çok sunuculu veya ek seçenek içeren URI reddedilir. Bağlantı hataları ham sürücü mesajı olmadan raporlanır. Sunucu bu çalışmada MongoDB 8.0.38 idi.
- Canlı işlem mevcut TMDb kimlik doğrulamasına, iletişim bilgisi içeren Wikidata User-Agent ayarına ve `data/raw/imdb` altındaki Basics ile Ratings arşivlerine ihtiyaç duyar. Ortam sırlarını komuta veya kaynak dosyalara ekleme. Yerel IMDb okuyucusu tarama sırasında mevcut geçici dizin mekanizmasını kullanır.
- [Wikidata lisansı](https://www.wikidata.org/wiki/Wikidata:Licensing) kapsamındaki yapılandırılmış alanlar seçilir. Kişinin TMDb kimliği [P4985](https://www.wikidata.org/wiki/Property:P4985) üzerinden de doğrulanır. Wikidata kaynaklı sayısal kimlik ve MBID değerleri bağımsız kaynak kayıtlarıyla karıştırılmaz. TMDb ve IMDb belgeleri, görseller, ham yanıtlar, teklifler veya Spotify verileri MongoDB'ye aktarılmaz. [TMDb / JustWatch](https://developer.themoviedb.org/reference/movie-watch-providers) Türkiye sonuçları yalnız bellekte kontrol edilir. Bu çalışma yayın veya diğer kaynakların kalıcı aktarımı için izin sağlamaz.

## Canlı karşılaştırma akışı

1. [Bağlantı](../etl/load/mongodb_connection.py) süre sınırlı ping yapar. [Kurulum](../etl/load/mongodb_setup.py) önceden yönetilmeyen dolu bir koleksiyonu veya farklı bir doğrulayıcıyı devralmaz. [İndeks modülü](../etl/load/mongodb_indexes.py) var olan tanımları karşılaştırır. Çelişen tanımları silmez.
2. [Kaynak ve doğrulama](../etl/load/catalogue.py) bir film için bir detay ve bir platform sorgusu yapar. Üç film için en fazla altı TMDb ve dokuz Wikidata denemesi yapılır. Bu profilde otomatik HTTP tekrarı yoktur. Yerel arşivler çalışma başına bir kez taranır. Türkçe film etiketi tercih edilir, yoksa İngilizce kullanılabilir.
3. Film kimliği ve türü 4.5, yönetmenler 4.6, edebi eser ve yazarlar 4.7, albüm ve besteciler 4.8, TR gözlemleri 4.9 üzerinden kontrol edilir. [4.10](validation.md) sonucu `ready` olmalıdır. Canlı profilde yönetmen ve TR gözlemi aranır. Kitap ve albüm isteğe bağlıdır. İlişki sağlandığında kanıtları denetlenir. Kalıcı oyuncu verileri IMDb toplu yüklemesinden gelir.
4. [Alan seçimi](../etl/load/projection.py) kaynak kimliklerini çözer, paylaşılan eser ve kişi kayıtlarını tekilleştirir. İki farklı belgeyi işaret eden kimlikler veya doğrulanamayan yönetmen eşleşmesi yüklemeyi keser. Film ve platform yanıtlarının içindeki metinler kopyalanmaz.
5. [Yükleyici](../etl/load/mongodb_loader.py) sunucunun [belge ifadeleri](https://www.mongodb.com/docs/manual/reference/operator/aggregation/documents/) ile değişecek tüm kayıtları ilk yazmadan önce sınar. [Kısmi benzersiz indeksler](https://www.mongodb.com/docs/manual/core/index-partial/) yalnızca ilgili kimlik mevcutsa devreye girer. Yeni belgelerde `$setOnInsert`, değişikliklerde `$set` kullanılır. Alanı eksik yeni veri eski değeri silmez. Kimlikler ve oluşturma zamanı korunur. Başlık, ad, eser türü ve ilk yayın yılı daha yeni bilgiyle değişebilir. Eski veya çelişen değişiklikler reddedilir. İçerik değişmemişse zaman damgaları da korunur.
6. Her başarılı yükleme yeni bir doğrulama özeti oluşturur. [Denetim](../etl/load/mongodb_audit.py) şema, indeks, belge ve referans hedeflerini yeniden okur. Toplam içerik sayısına çalışma günlükleri dahil edilmez.

## Hata ve yeniden çalıştırma

Yerel sunucu tek düğümlüdür. MongoDB [tek belge düzeyinde atomik yazmayı](https://www.mongodb.com/docs/manual/core/write-operations-atomicity/) destekler. Bütün çalışma için geri alma taahhüdü yoktur. Bir ağ veya süreç kesintisinde bazı belgeler yazılmış olabilir. Önce `--check` ile durumu incele. Nedeni giderdikten sonra aynı seçimle yeniden çalıştır. Aynı anahtardaki değişmeyen kayıtlar atlanır. Eş zamanlı değişiklikler tarih ve kimlik koşullarıyla denetlenir. Kaynaktan kaybolan bağlantılar otomatik silinmez. Hata durumunda JSON çıktısındaki aşama ve hata sınıfı incelenir. Günlük özeti, içerik adımlarından sonra ve son denetimden önce yazılır.

## İlk üç filmin tarihsel doğrulaması · 17 Aralık 2026

| Ölçüm | Sonuç |
|---|---|
| Kurulum | 18 koleksiyon ve 18 doğrulayıcı. 50 uygulama indeksi, bunların 32'si benzersiz. Dahili 18 _id indeksiyle toplam 68. |
| İlk yükleme | Dune: Çöl Gezegeni, Yüzüklerin Efendisi: Yüzük Kardeşliği ve Baba. 39 satır kontrolü temiz, 33 içerik belgesi. |
| Güncelleme | Üç eserin yayın yılı eklendi. 30 kayıt değişmedi. Aynı veri tekrarlandığında 33 değişmeyen, 0 yeni, 0 güncellenen içerik. |
| Tek komutlu son canlı çalışma | 127,562 saniye. 6 TMDb ve 7 Wikidata denemesi. 33 değişmeyen içerik. 30 geçerli referans, 0 sahipsiz bağlantı, 0 geçersiz belge. |
| 5.4–5.8 boyunca | Ön kontroller dahil 12 TMDb ve 16 Wikidata HTTP denemesi. 4 başarılı doğrulama günlüğü. |
| Koleksiyon kapsamı | movies, people, movie_credits, books, authors, book_authorships, movie_book_relations, artists ve soundtracks için üçer belge. movie_soundtrack_relations içinde altı bağlantı. |
| Boş koleksiyonlar | book_editions, soundtrack_releases, recordings, tracks, watch_providers, availability_observations ve movie_availability bu yükleme profilinde kalıcı veri almıyor. |

[Kaynak seçimi ve komutlar](../etl/pipeline.py) sınırlı örnek için doğrulandı. Bu sonuç tüm katalog hakkında doğruluk veya performans garantisi vermez.

## Salt okunur yerel entegrasyon testi

Aşağıdaki geçici bayrak yalnızca ilgili test sürecinde kullanılır. Deneme amaçlı belge sunucudaki ifade içinde üretilir ve koleksiyona eklenmez.

```powershell
$env:CINENEXUS_MONGODB_TEST = "1"
try {
    .\venv\Scripts\python.exe -m pytest tests/integration/test_mongodb_local.py -m mongodb_local -q -rs
} finally {
    Remove-Item Env:CINENEXUS_MONGODB_TEST
}
```

## İlk sürümün test sonuçları · 17 Aralık 2026

52 yeni çevrimdışı test geçti. Tam pakette ve ağ erişimi engelli tekrarında ayrı ayrı 1.514 geçti, 0 başarısız, 8 atlandı. Altı canlı kaynak testi ve iki yerel entegrasyon testi varsayılan koşuda devre dışıydı. MongoDB yerel testi ayrıca seçilerek çalıştırıldı ve geçti. Sunucuda geçerli ve hatalı belge kontrolü koleksiyona deneme verisi yazmadan sınandı. Derleme, pip check ve git diff --check başarılı. Ortam dosyalarında aynı 94 değişken adı var.
