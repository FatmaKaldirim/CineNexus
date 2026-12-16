# 4.2 — Eksik verilerin yönetimi

Bir alanın yokluğu, değerin bilinmediğini, kayda uygulanmadığını veya bu yanıtta sunulmadığını gösterebilir. Örneğin filmin bitiş yılı genellikle uygulanamaz. Bir servis hatası da eserin mevcut olmadığını göstermez.

## Pandas ile inceleme

None, NaN, NaT ve pd.NA için pd.isna kullanılır. Boş metin ve IMDb işareti bu kontrolden kaçabilir. Alan yolunun hiç bulunmaması ayrıca sayılır. Sadece tanınan işaretler ve boş metinler çalışma kopyasında eksik değer gösterimine çevrilir. Sayısal alandaki Unknown gibi ifadeler başlık alanında gerçek bir ad olabilir. Sıfır korunur. Oy sayısı sıfırken puan yorumlanmaz, sıfır bütçe kesin maliyet kanıtı sayılmaz. Boş liste tek başına hizmetin bulunmadığını kanıtlamaz.

```python
import pandas as pd
from etl.transform.cleaning import clean

df = pd.DataFrame({"tconst": ["tt0000001", " "],
                   "averageRating": [r"\N", 7.0], "numVotes": [0, 10]})
print(df.isna().sum())  # Boşluk ve kaynak işareti henüz Pandas null değeri değil.
result = clean(df, "imdb", "ratings")
print(result.report["fields"]["averageRating"])
print(result.reasons)  # İkinci satırın zorunlu kimliği boş.
assert len(result.accepted) + len(result.review) == len(df)
assert result.frame.iloc[0]["numVotes"] == 0
```

copy ile çalışma tablosu ayrılır. iat konumla hücreye erişir, iloc kabul ve inceleme gruplarını seçer. Zorunlu alanda eksik veya geçersiz değer saptanırsa review özgün satırı saklar. reasons sıfırdan başlayan satır konumunu ve gerekçeyi verir. İsteğe bağlı eksikler kaydı elemez. frame bütün satırları tutar. Kimlik biçimlerinin kapsamlı doğrulaması bu adımın dışında kalır.

## Kaynak kuralları

[Alanların tam listesi](../etl/transform/cleaning.py) içinde RULES çiftlerinin ilk öğesi zorunlu, ikincisi isteğe bağlı alanları gösterir.

| Kaynak | Zorunlu alanlar | İsteğe bağlı örnekler |
|---|---|---|
| IMDb | tconst, Basics için ayrıca titleType ve primaryTitle | yıl, süre, tür, oy, puan |
| TMDb | Film ve kişide kimlik ve başlık veya ad, filmografi ve dış bağlantılarda kimlik | görsel, bütçe, biyografi, ölüm tarihi |
| TMDb yayın | Film kimliği ve ülke, sağlayıcı satırında ayrıca sağlayıcı kimliği ve adı | kiralama, satın alma, abonelik, logo |
| Open Library | key ve title | ISBN, yazar, baskı tarihi |
| Google Books | id ve volumeInfo.title | sayfa, dil, önizleme |
| Wikidata | Öğe için source_id, sorgu için item, prop ve value değerleri | dil etiketi, veri türü |
| MusicBrainz | id ve title, sanatçı için id ve name | süre, sanatçı kredisi, ilişkiler |
| Spotify | id ve name | popülerlik, kapak, önizleme |

Kanıt varsa evidence parametresine (satır konumu, alan yolu) anahtarıyla restricted, not_provided, api_failure, not_applicable veya confirmed_empty bilgisi verilebilir. Sebep bilinmiyorsa tahmin yapılmaz. before ve after eksiklik tanımına giren alanları sayar, uygulanamayanlar dahildir. nulls_before ve nulls_after yalnız mevcut skaler Pandas eksiklerini sayar. İşaret çevrildiğinde ikinci ölçü artabilir. Veri doldurulmadığı için ilk ölçü sabit kalabilir.

## Çalıştırma

```powershell
.\venv\Scripts\python.exe -m etl.transform.cleaning_runner --source imdb --category basics --limit 1000 --size 500 --dry-run
.\venv\Scripts\python.exe -m etl.transform.cleaning_runner --source imdb --json
.\venv\Scripts\python.exe -m pytest tests/test_cleaning.py -q
```

Varsayılan çalışma yereldir. --live dış servisleri etkinleştirir. --dry-run önerileri sayar, --json seçilirse toplu özet data/processed/cleaning altında yazılır. Satır içerikleri bu rapora eklenmez. İlk N kayıt alınır, kategori başına üst sınır 10.000 satırdır. Parçalama çalışma tablolarını sınırlar. memory_usage(deep=True) iç içe nesnelerin tamamını ve süreç belleğinin tepe değerini ölçmez.

## 16 Aralık 2026 doğrulaması

Yerel IMDb arşivlerinin ilk 1.000'er satırı ve 16 HTTP denemesiyle sınırlı canlı örnekler kullanıldı. TMDb örnekleri Interstellar, Dune (2021), The Godfather ve The Shawshank Redemption filmlerini kapsadı.

| Kaynak | Satır | Önce | Sonra | İnceleme |
|---|---:|---:|---:|---:|
| IMDb | 2000 | 1511 | 1511 | 0 |
| TMDb | 1902 | 1225 | 1225 | 0 |
| Open Library | 2 | 4 | 4 | 0 |
| Google Books | 1 | 0 | 0 | 0 |
| Wikidata | 8 | 14 | 14 | 0 |
| MusicBrainz | 63 | 0 | 0 | 0 |
| Spotify | 5 | 10 | 10 | 0 |
| Toplam | 3981 | 2764 | 2764 | 0 |

Satırlar farklı kayıt türlerini kapsar. IMDb'de 1.000 bitiş yılı, 494 süre, 16 tür ve bir başlangıç yılı eksikti. TMDb'de 863 profil görseli, 358 bölgesel seçenek ve dört kişi alanı eksikti. Dört film satırında eksik bulunmadı. Open Library'de iki yayın tarihi alanı, açıklama ve konular, Wikidata'da altı veri türü ve sekiz dil etiketi, Spotify'da beşer önizleme ve popülerlik alanı eksikti.

IMDb okuyucusu kaynak işaretini önceden dönüştürüyor. Bu örneklemde ek dönüşüm gerekmedi. MusicBrainz baskısı ve 62 parça alındı, ayrı kayıt detayı sunucu hatası verdi ve tabloya dahil edilmedi. En büyük parça tahmini 296.216 bayt, raporlanan işlem sürelerinin toplamı yaklaşık 0,108 saniye, ağ dahil komut yaklaşık 8,1 saniye sürdü.

Yerel summary_07e52cc5fa494f689d967a0fe6252fd3.json sonradan eklenen Pandas null sayaçlarını ve kural listesini içermez. Bu ekler çevrimdışı sınandı. 34 yeni test dahil iki tam koşuda ayrı ayrı 1.107 test geçti, yedi entegrasyon testi atlandı. İkinci koşuda ağ erişimi engellendi.
