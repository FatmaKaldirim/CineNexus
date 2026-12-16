# 4.3 — Tekrarlanan kayıtların temizlenmesi

Tekrar kararı aynı kaynak ve kategori içinde verilir. Aynı ad bir kimlik kanıtı sağlamaz. Kaynak güncelleme ve toplama zamanları ayrı tutulur. İkisi de otomatik üstünlük sağlamaz. Sayfa numarası dışında eşit içerikte ilk satır korunur. Çelişen grupta ilk satır dahil bütün sürümler incelemeye gider. Eksik anahtarlar da korunur. İç içe tür, şirket, seri, anahtar kelime, görsel, video ve diğer liste öğelerinde sözlük anahtar sırası önemsizdir. Liste sırası ve tekrarları korunur, tekrarlanan öğeler sayılır.

## Anahtarlar

- TMDb film ve kişi için id, ilişkide credit_id veya film, kişi ve karakter ya da bölüm ve görev kullanılır. Bölge için film ve ülkeye, sağlayıcı için ayrıca platform ve seçeneğe bakılır. Farklı gözlem dönemleri korunur.
- IMDb Basics ve Ratings ayrı işlem görür. tconst metin kalır. IMDbIndex parmak izi ve içerik özeti parçalar arasında karşılaştırılır.
- Open Library eser ve baskıda key, Google Books ciltte id, Wikidata öğesinde source_id ve sorguda öğe, özellik, değer üçlüsü kullanılır. Eşdeğer ISBN-10 ve ISBN-13 farklı kimlikleri incelemeye yönlendirir.
- MusicBrainz ve Spotify için kendi kategorilerindeki id kullanılır. Albüm, disk ve sıra bilgileri varsa parça anahtarına katılır. Ortak ISRC farklı kimliklerde inceleme gerektirir.

## Kullanım

```python
from etl.transform.deduplication import deduplicate, plan

accepted, review, report = deduplicate(frame, "tmdb", "movie")
decision = plan(iter(parts), "imdb", "ratings", dry_run=True)
```

```powershell
.\venv\Scripts\python.exe -m etl.transform.deduplication_runner --source imdb --limit 1000 --size 500 --json
```

CLI varsayılan olarak yerel çalışır. --live sınırlı örneklemeyi açar. --dry-run öneriyi bildirir. JSON yalnız özet içerir. plan küresel satır konumlarını döndürür. Tam satırlar yerine en fazla 10.000 satırın özetleri tutulur. Bellek maliyeti örneklemle artar. Büyük arşivin tamamı bu koşuda taranmaz.

sort_values ilk konumu, duplicated tam tekrarları, value_counts anahtar sıklığını belirler. groupby ile nunique aynı anahtardaki içerik çeşitliliğini ölçer. drop_duplicates yalnız güvenli gruplara uygulanır. Girdi = kabul + inceleme + kaldırılan. Tekrar oranı, geçerli anahtarların ilk gözlemden sonraki sayısının tüm satırlara yüzdesidir.

## 16 Aralık 2026 sonuçları

| Kaynak | Önce | Sonra |
|---|---:|---:|
| IMDb | 2000 | 2000 |
| TMDb | 1902 | 1902 |
| Open Library | 2 | 2 |
| Google Books | 1 | 1 |
| Wikidata | 8 | 8 |
| Spotify | 5 | 5 |

3.918 satırda eksik anahtar, tekrar, çelişki ve inceleme sayıları sıfırdı. MusicBrainz isteği sunucu hatası verdi, sürüm ve parça kuralları sentetik örneklerle sınandı. 15 HTTP denemesi yapıldı. Parça tahmini en çok 296.216 bayt, kategori süreleri toplamı yaklaşık 0,255 saniye. İndeks boyutu ayrı raporlanır. 23 yeni testle tam koşu 1.130 geçti ve 7 atlandı.
