# 4.1 — Pandas ile Verilerin İncelenmesi

16 Aralık 2026 · Pandas 3.0.1 · NumPy 2.5.5

## Çalıştırma

Proje kökünde varsayılan koşu ağ kullanmaz. İlk komut IMDb dosyalarını ayrı profiller. İkinci komut mevcut yerel dosyaları tarar. Üçüncü komut yalnızca yerel dosyası bulunmayan seçili kaynak için ağ erişimine izin verir.

```powershell
.\venv\Scripts\python.exe -m etl.transform.profile_runner --source imdb --limit 1000
.\venv\Scripts\python.exe -m etl.transform.profile_runner --source all --json
.\venv\Scripts\python.exe -m etl.transform.profile_runner --source tmdb --live --limit 100
```

Kaynak seçenekleri all, imdb, tmdb, open_library, google_books, wikidata, musicbrainz ve spotify. --json seçildiğinde data/processed/profiles altında benzersiz adla atomik özet yazılır. Girdilere yazılmaz. Sonuçlar Git kapsamı dışındadır. Mevcut dosya bozuksa kendiliğinden ağa geçilmez. Kaynak başına ilk 10 dosya, dosya veya canlı kategori başına ilk 1–10.000 kayıt alınır. Bu seçim rastgele veya temsili değildir. Canlı istemciler sabit örnekleri kullanır. Kaynak başına üst sınırlar sırasıyla TMDb 5, Open Library 2, Google Books 1, Wikidata 1, MusicBrainz 2, Spotify 2 denemedir. Otomatik HTTP retry kapalıdır. Her yeni çalıştırma yeni bütçe kullanır.

## Pandas ile okuma

DataFrame satır ve sütunlardan oluşan bir tablo, Series ise bir sütun gibi etiketli tek boyutlu dizidir. Aşağıdaki küçük eğitim örneği sentetiktir.

```python
from etl.transform.profiling import as_frame, preview, profile

frame = as_frame([{"id": "01", "film": {"runtime": 90}},
                  {"id": "02", "film": {"runtime": None}}])
minutes = frame["film.runtime"]
print(minutes.isna().sum())
print(preview(frame)["head"])
print(profile(frame, "demo", "film")["fields"]["film.runtime"])
```

- as_frame sözlük veya nesne listesinde pandas.json_normalize ile iç içe anahtarları açar. Listeler tek hücre olarak kalır. Kalıcı normalizasyon yapılmaz. JSON dosyaları 8 MB sınırıyla okunur.
- chunks CSV ve TSV için metin tipini korur. TSV.GZ dosyalarını parçalar. İki IMDb arşivinde mevcut Dataset.chunks başlık ve satır genişliği denetimini uygular. IMDb eksik işareti null okunur. Yalnız aynı dosyanın sınırlı parçaları örnek tabloya alınır.
- preview ile head, tail ve sabit tohumlu sample yerel bellekte incelenebilir. Bu ham görünümleri dışarı aktarmayın. Raporda yalnız boyutları saklanır.
- shape, columns, index, dtypes ve info yapıyı tanımlar. memory_usage(deep=True) indeks dahil DataFrame tahminidir. İç içe nesnelerin tüm maliyetini veya süreç tepe belleğini ölçmez.
- isna eksik hücreleri, blank boş metni sayar. Alanın tümüyle yokluğu seçili zorunlu inceleme alanlarına göre absent_fields içinde ayrıca gösterilir. Sıfır bütçe, gelir ve sayfa sayısı belirsiz olabilir. Tek başına gerçek sıfır kabul edilmez.
- nunique ve value_counts benzersizlik ve dağılımı ölçer. Ham metinleri korumak için çoğu dağılımda en büyük beş grubun yalnız büyüklükleri vardır. duplicated ilk örnekten sonraki tam satır tekrarlarını sayar. İç içe nesneler karşılaştırma için geçici olarak sıralı JSON’a çevrilir.
- Sayısal görünümde describe, geçersiz tür ve sıfır sayısı hesaplanır. Çeyrekler arası aralığın 1,5 katı dışındaki değerler yalnızca inceleme adayıdır. Üçten az geçerli canlı değerde ayrıntılı sayısal özet bastırılır. Gizli alanlar ve ham kayıtlar rapora konmaz. Eksik yüzdesinin paydası raporlanan alan sayısı × örnek satır sayısıdır.

## Gerçek örnek ölçümleri

İki yerel arşiv dışında kalıcı ham dosya bulunmadı. Diğer örnekler istemci yanıtlarından bellekte incelendi. Farklı kategorilerin satırları farklı varlıkları temsil eder. Her ölçülen tabloda tam satır tekrarı sıfırdır.

| Kaynak ve kategori | Satır × sütun | Eksik hücre | Eksik % | Bayt |
|---|---:|---:|---:|---:|
| IMDb Basics | 1000 × 9 | 1511 | 16,789 | 541971 |
| IMDb Ratings | 1000 × 3 | 0 | 0 | 161490 |
| TMDb film | 1 × 33 | 0 | 0 | 6312 |
| Oyuncu | 39 × 12 | 0 | 0 | 17630 |
| Ekip | 271 × 11 | 194 | 6,508 | 124960 |
| Yönetmen | 1 × 14 | 2 | 14,286 | 5268 |
| Filmografi | 1 × 3 | 0 | 0 | 972 |
| Harici kimlikler | 1 × 11 | 7 | 63,636 | 480 |
| Ülke ve bölge | 122 × 5 | 0 | 0 | 22580 |
| Sağlayıcı seçenekleri | 556 × 7 | 0 | 0 | 150692 |
| Open Library Work | 1 × 18 | 0 | 0 | 2837 |
| Open Library Edition | 1 × 24 | 0 | 0 | 1914 |
| Google Books Volume | 1 × 45 | 0 | 0 | 10390 |
| Wikidata SELECT satırları | 8 × 7 | 6 | 10,714 | 3497 |
| Spotify adayları | 5 × 14 | 10 | 14,286 | 4920 |
| MusicBrainz | Ölçülemedi | — | — | — |

İlk koşu süreleri saniye cinsinden IMDb 0,042, TMDb 1,446, Open Library 1,260, Google Books 0,592, Wikidata 0,587, MusicBrainz 0,395 ve Spotify 1,691. İlk koşuda 12 HTTP denemesi yapıldı. MusicBrainz için tek ek deneme de APIServerError verdi. Durum kodu raporlanmadı. Sentetik kayıt kullanılmadı.

## Kaynak farkları ve ileri inceleme

- IMDb Basics örneği tüm yapım türlerine açık. startYear 1, endYear 1000, runtimeMinutes 494 ve genres 16 eksik. Ratings puan ve oyları ayrı taşır. tconst üzerinden eşleştirme yapılmadı. TMDb id ve imdb_id yanında başlık, orijinal başlık, tarih, süre, tür, özet, puan, oy, popülerlik, bütçe, gelir, ülkeler, dil, şirketler, görsel yolları ve anahtar kelimeler döndürdü. Filmde bir boş metin var.
- TMDb cast ve crew filmle kişi arasındaki rol ve görevleri taşır. 194 ekip satırında profile_path eksik. Yönetmen örneğinde doğum, biyografi, isim ve profil alanları mevcut. deathday ile homepage boş. Ölüm tarihinin boş olması hata sayılmaz. Filmografi iki iç liste içerir.
- TMDb ülke bazında link ve seçenek listeleri verir. 122 bölgenin 3’ünde abonelik, 61’inde kiralama, 51’inde satın alma seçeneği dönmedi. Bu sayılar katalog yokluğu kanıtı değildir. Seçenek tablosunda ülke, film kimliği, tür, sağlayıcı kimliği, isim ve logo referansları incelendi. Yayında JustWatch atfı korunmalı.
- Work örneğinde first_publish_date anahtarı yok. Edition baskı tarihi, yayıncı, yazar, dil, sayfa ve iki ISBN biçimini taşır. Volume içinde volumeInfo, industryIdentifiers, açıklama, kategoriler, kapak, satış ve erişim farklı yapıdadır. Wikidata P144, P50, P577 ve P648 ayrı bağlardır. Altı bağda datatype yokluğu RDF terimiyle ilişkili olabilir. Kimlik ve tarih farkları düzeltilmedi. Önceki çelişkiler [sorun listesinde](known_issues.md).
- Spotify adaylarında preview_url ve popularity her beş satırda eksikti. Track ve albüm kimlikleri, sanatçı listesi, süre, ISRC, tarih ve bağlantı alanları kontrol edildi. Sanatçı kredisi besteciyi tek başına kanıtlamaz. exact_isrc kayıt kimliği kanıtıdır. Film ilişkisi aday kalır. Spotify içerikleri loglara, yapay zekâ araçlarına veya kalıcı kataloglara aktarılmaz.
- MusicBrainz için sadece kod şeması incelendi. Release, release-group, media, tracks ve recording ayrı düzeylerdir. MBID, artist-credit, length ve isrcs alanları Spotify kimlikleriyle eşleştirilmedi. Gerçek veri profili açık.

Gelecekte alanların uygulanabilirliği, boş metin, bilinmeyen değer ve sıfır anlamları kaynak bazında değerlendirilmelidir. Hiçbir satır silinmedi veya doldurulmadı.

## Test kanıtı

19 yeni sentetik test geçti. Tam koşu ve DNS ile soket erişimi engellenen koşuda 1.073 geçti, 7 entegrasyon testi atlandı. compileall ve pip check başarılı. Kontrollü canlı örnekleme Pytest’ten bağımsız yapıldı.
