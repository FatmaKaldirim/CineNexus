# 4.4 — Tarih ve sayısal veri formatlarının standartlaştırılması

Normalizasyon bir alanı anlamını ve kaynağını koruyarak tutarlı bir biçime dönüştürür. Örneğin metin olarak gelen oy sayısı sayısal karşılaştırmayı güçleştirir. Kimlikteki baştaki sıfırlar ise anlamlıdır. Bu nedenle her kaynak kendi profiliyle işlenir.

## Kullanım

```python
import pandas as pd
from etl.transform.normalization import normalize, profile

raw = pd.DataFrame([{"tconst": "tt0000001", "averageRating": "8.7", "numVotes": "123"}])
result = normalize(raw, "imdb", "ratings")
assert result.frame.loc[0, "imdb_id"] == "tt0000001"
assert result.frame.loc[0, "imdb_rating"] == 8.7
assert result.original.equals(raw)
print(result.report["fields"]["numVotes"])
print(profile("imdb", "ratings")["averageRating"])
```

```powershell
.\venv\Scripts\python.exe -m etl.transform.normalization_runner --source imdb --category ratings --limit 1000 --size 500 --dry-run
.\venv\Scripts\python.exe -m etl.transform.normalization_runner --json
.\venv\Scripts\python.exe -m pytest tests/test_normalization.py -q
```

Yerel örnekler önceliklidir. --live yalnız açıkça seçilirse sınırlı API örneklemesi yapar. --json yalnız toplu raporu data/processed/normalization altına yazar. --dry-run sonuç tiplerini hesaplar ve özgün tabloyu döndürür. Varsayılan sınır kategori başına ilk 1.000 satır, üst sınır 10.000 satırdır. JSON dosyaları boyut sınırıyla tek seferde okunur. TSV, CSV ve IMDb arşivleri parçalı okunur.

4.1 profiliyle alanlara bakılabilir. 4.2 clean sonucundaki accepted tablosu 4.3 deduplicate fonksiyonuna, onun kabul tablosu normalize fonksiyonuna verilebilir. CLI bu aşamaları otomatik zincirlemez. Her biri bağımsız ölçüm yapar.

## Alan kuralları

- Kısa metinlerde Unicode NFC, dış boşluk temizliği ve sözcük arası boşluk düzenlemesi yapılır. Arama için ayrı bir casefold sütunu üretilir. Açıklamalardaki satır sonları korunur.
- Pandas string, Int32, Int64, Float64 ve boolean tiplerinde pd.NA kullanılır. Tarih-saat alanları pd.to_datetime ile datetime64[ns, UTC] biçimine gelir. Saat dilimi bilinmiyorsa inceleme gerekir. NaT zaman alanındaki eksikliği gösterir.
- 1965, 2021-10 ve 2021-10-25 sırasıyla yıl, ay ve gün hassasiyetinde metin olarak kalır. Ayrı precision alanı hassasiyeti belirtir. Kaynağın sıralaması biliniyorsa date_order için DMY veya MDY seçilebilir.
- Tamsayılarda NumPy iinfo ile taşma, ondalıklarda pd.to_numeric ve np.isfinite ile geçerlilik denetlenir. Yalnız açık kaynak kuralıyla number_style en seçilirse 1,000 → 1000 ve comma seçilirse 8,7 → 8.7 dönüşümü yapılır.
- IMDb ve TMDb puanları ayrı 0–10 ölçeklerindedir. Oy sayısı negatif olamaz. Popülerlik ayrı kalır. Para için Decimal kullanılır. TMDb sıfırları doğrulanmamış olarak işaretlenir. Para birimi verilmezse türetilmez. Önceden float olarak yuvarlanmış girdinin kaybolan basamakları geri getirilemez.
- Film süresi dakika, müzik süresi milisaniye ve Decimal saniye olarak tutulur. Örneğin 1234 ms → 1.234 s. Birim dönüşümü sayısı ayrıca izlenir.
- ISO 3166-1 için mevcut tzdata listesindeki 249 kod kullanılır. Dil için sınırlı üç harf eşlemesi ve mevcut ISO 639-1 yardımcısı kullanılır. eng → en ve pt-br → pt-BR. Eşlenemeyen kodlar özgün tabloda kalır. Üretim, doğum ve erişim ülkeleri ayrı alanlardır.
- HTTPS adresleri kaynak alan adı kurallarıyla kontrol edilir. TMDb görsel dosya yolu göreli kalır. Spotify bağlantısı tür ve kimlikle karşılaştırılır. Medya indirilmez. Doğrulanamayan bağlantılara otomatik adres üretilmez.
- Liste sırası, nesne yapısı ve boş liste korunur. Bir alt alan geçersizse yapılandırılmış alanın tamamı inceleme gerektirebilir. Özgün içerik original içinde tutulur.

## Kaynak profilleri

[Modüldeki](../etl/transform/normalization.py) profile fonksiyonu özgün yol, hedef ve dönüştürücüyü sağlar. Her rapor kaynak, kategori, UTC işlem zamanı ve işlenen yollar için gözlenen tip, çıktı tipi, birim, eksiklik kuralı, doğrulayıcı ve sayaçları içerir. Yapılandırılmış girdide nested üst nesne içindeki yolu ifade eder.

| Kaynak | Özgün alan | Hedef ve doğrulama |
|---|---|---|
| IMDb | tconst, averageRating, numVotes | imdb_id metin, imdb_rating Float64, imdb_vote_count Int64 |
| TMDb | id, runtime, vote_average, budget | tmdb_id pozitif Int64, runtime_minutes Int64, tmdb_rating Float64, budget Decimal |
| Open Library | key, publish_date, first_publish_date | Eser ve baskı anahtarları ayrı, edition_date ve first_publish_date ayrı |
| Google Books | id, volumeInfo.pageCount, industryIdentifiers | Büyük küçük harfe duyarlı volume_id, page_count Int64, sağlama basamaklı ISBN |
| Wikidata | item.value, prop.value, value.value | QID doğrulaması, özellik URI ve özgün iddia değeri |
| MusicBrainz | id, recording.id, length | Ayrı UUID alanları, duration_ms Int64 |
| Spotify | id, album_id, isrc, duration_ms | Harf duyarlı ayrı kimlikler, ISRC biçimi, Decimal saniye |

original girdiyi, frame çalışma çıktısını, issues satır konumu ve hata türünü taşır. Bir dönüşüm başarısızsa hedef değer eksik bırakılır. Alan sayacı için başarı + hata + eksik = işlenen satır sayısı kontrol edilir. Hiç görülmeyen alanların kapsam analizi 4.2'ye aittir. Rapor satır içeriğini içermez.

## 16 Aralık 2026 doğrulaması

| Örnek | Gözlenen dönüşüm |
|---|---|
| IMDb | averageRating string → Float64, örnek 5.7. numVotes string → Int64 |
| TMDb | runtime object → Int64. Dune 155, Interstellar 169, The Godfather 175 dakika |
| Open Library Dune | Oct 25, 2016 → 2016-10-25, baskı 720 sayfa |
| Google Books Dune | published_date 2016-10-25, page_count Int64 720 |
| Spotify | Hans Zimmer ve Dune sorgusunun beş adayında süre object → Int64 ve Decimal saniye |

İlk tarama 15 HTTP denemesi ve yerel arşivlerden 3.918 satır içerdi. 22.316 alan başarıyla işlendi, 2.624 eksik korundu, beş satırda altı alan doğrulanamadı. Başarısız kimlik ve sayısal dönüşüm yoktu. En büyük çıktı parçasının DataFrame bellek tahmini 475.011 bayt, kategori sürelerinin toplamı 0,133 saniyeydi. Bu değerler tüm süreç belleğini ve ağ süresini kapsamaz.

Open Library için İngilizce ay adı ve TMDb filmografisinde boş rol desteği eklendi. İki ek istekle yalnız bu iki kayıt yeniden sınandı. 13 alan başarılı, sıfır hata. Tüm örneklem yeniden çekilmedi. İki TMDb homepage alanı ve Google Books previewLink ile imageLinks alanları açık kaldı. MusicBrainz sunucu hatası verdi. UUID ve süre örnekleri sentetiktir. Son sayaç ve zaman biçimi denetimleri çevrimdışı doğrulandı.

İlk rapor summary_489c0c774ec14819aa4aa06cd1de7b81.json ve hedefli kontrol recheck_5decbaf7ce2c4bd492cc2dda962f3086.json yerelde saklanır.

54 yeni test dahil normal ve ağ engelli tam koşularda ayrı ayrı 1.184 test geçti, 7 entegrasyon testi atlandı. compileall ve pip check başarılı.
