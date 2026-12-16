# 4.5 — TMDb ve IMDb kayıtlarının ortak ID üzerinden eşleştirilmesi

TMDb film kataloğu için açıklama, görsel, yapım, finans ve tanıtım bilgilerini sağlar. IMDb yerel Basics ve Ratings dosyaları yapım türünü, bağımsız puan ve oy sayılarını getirir. Bir film puan olmadan da katalogda kalabilir.

## Kimlik ve karar

CineNexus mantıksal anahtarı film:tmdb:<id> biçimindedir. İsteğe bağlı IMDb kapsamı film:imdb:<tconst> kullanır. Bunlar kaynak referanslarıdır. Kalıcı ObjectId üretilmez. Sonradan iki kaynağa bağlanacak tek kaynaklı bir kaydın kimlik geçişi ayrıca ele alınmalıdır.

1. imdb_id ve tconst birebir eşitse exact_match kullanılır. Baştaki sıfırlar korunur.
2. TMDb external_ids içinde aynı filmle doğrulanmış IMDb kimliği kullanılabilir.
3. find_results ile sunulan IMDb aramasında yalnız bir movie_results öğesi bulunmalı ve TMDb kimliği eşleşmelidir. İkinci ve üçüncü yöntem verified_external_id_match üretir. Otomatik ek arama isteği yoktur.
4. Başlık veya orijinal başlık sadeleştirilerek karşılaştırılır. Bilinen farklı yıllar elenir. Süre benzerliği kanıta yazılır. Aday candidate_match olarak kalır.

Uyuşmayan kimlikler conflicting_match, çoğul adaylar ambiguous_match, eksik ve biçimi bozuk anahtarlar missing_identifier ve invalid_identifier durumundadır. unmatched_tmdb kaynakta karşılığı bulunmayan geçerli anahtarı, unmatched_imdb kullanılmayan geçerli IMDb satırını gösterir. Kanıt, yöntem, UTC zamanı ve inceleme durumu kararla taşınır. Karar tablosundaki konumlar özgün kaynak satırlarına gider.

## Birleştirme ve izlenebilirlik

Pandas isin ile ortak anahtarlar seçilir. Boş ve yinelenen anahtarlar dışarıda tutulur. merge ve join işlemlerinde one_to_one doğrulanır. Çelişkili TMDb kimliğine sahip satırlar kaynaklarıyla birlikte matches içinde kalır, review içinden konumla erişilir. Tekil TMDb kimliği olan filmler aday veya eksik eşleşme durumunda da korunur.

Başlık, özgün başlık, yıl, süre, tür ve yetişkin bilgisi için geçerli TMDb değeri, eksikse IMDb değeri seçilir. Sıfır süre bilinmeyen olarak işaretlenir. Farklı kurgu süreleri olabileceğinden iki sürüm conflicts içinde tutulur. selected seçim kaynağını, sources özgün değerleri, issues geçersiz alanları taşır. IMDb ve TMDb puan ve oy sayıları birbirinden bağımsızdır. adult bilinmiyorsa boş kalır. Finans ve medya alanlarında yalnız TMDb kullanılır.

## Kullanım

```python
from etl.transform.merging import merge_movies

result = merge_movies({"id": 1, "imdb_id": "tt0000001"}, {"tconst": "tt0000001"})
assert result["report"]["matched"] == 1
```

```powershell
.\venv\Scripts\python.exe -m etl.transform.matching_runner --dry-run
.\venv\Scripts\python.exe -m etl.transform.matching_runner --live --movie-id 157336 --json
```

Yerel girdi data/raw/tmdb/movie.json dosyasıdır. Yoksa available false döner. --live açıkça seçilir. --movie-id yinelenebilir. --limit üst sınırı 10 filmdir. --dry-run yazmayı engeller. --json yalnız toplu istatistikleri saklar. Veri saklama hakkı varsayılmaz.

IMDbExtractor.get_movies_by_imdb_ids tek sorguda benzersiz anahtarları alır, iki arşivi parçalarla birer kez okur. Bellek ölçümü en büyük arşiv parçasına aittir. Eşleşme oranı doğrulanmış çift sayısının sunulan TMDb satırlarına bölümüdür. IMDb tarafı sorgulanan kimliklerle sınırlıdır. Arşivin tümünden başlık adayı taranmaz. Ek adaylar merge_movies girişine ayrıca verilebilir.

## 16 Aralık 2026 doğrulaması

25 yeni test ile normal ve ağ engelli tam koşularda ayrı ayrı 1.209 test geçti, 7 test atlandı. compileall, pip check ve Git boşluk kontrolü başarılıydı.

İlk beş TMDb isteğinden Interstellar bağlantı hatası verdi. Başarılı dört yanıt, 13.038.912 Basics ve 1.740.146 Ratings satırı üzerinden tek toplu aramada 4/4 kesin eşleşti. Arşiv taraması dahil 30,81 saniye sürdü. En büyük arşiv parçası 53.552.268 bayttı. Dune uyarlamalarının hem TMDb hem IMDb kimlikleri farklı kaldı. Baba için homepage alanı doğrulanamadı. Tür adlarındaki dil veya sınıflandırma farkları inceleme bulgusu olarak saklandı.

| Film | TMDb | IMDb | Yıl | IMDb puanı | TMDb puanı | Dakika | Çelişen alanlar |
|---|---:|---|---:|---:|---:|---:|---|
| Dune | 438631 | tt1160419 | 2021 | 8,0 | 7,787 | 155 | Başlık, özgün başlık, tür |
| The Shawshank Redemption | 278 | tt0111161 | 1994 | 9,3 | 8,736 | 142 | Başlık, tür |
| The Godfather | 238 | tt0068646 | 1972 | 9,2 | 8,691 | 175 | Başlık, tür |
| Dune | 841 | tt0087182 | 1984 | 6,2 | 6,202 | 137 | Tür |
| Interstellar | 157336 | tt0816692 | 2014 | 8,7 | 8,495 | 169 | Başlık, tür |

Interstellar tek ek istekte alındı. İkinci yerel tarama 30,55 saniye sürdü ve 1/1 kesin eşleşti. Ana sayfa bağlantısı doğrulanamadı. Her iki koşu birlikte beş ayrı filmde exact_match üretti. Bu örneklem tüm katalog için başarı tahmini sağlamaz.
