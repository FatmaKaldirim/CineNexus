# Güncel aşama 3.10 — MusicBrainz devam ediyor

16 Aralık 2026 · [Yol haritası](roadmap.md) · [Sorun listesi](known_issues.md)

İlk sürüm çalışıyor. Sonraki iş kullanıcı istediğinde 3.10’daki eksikleri ele almak. 3.11 başlatılmadı. Bu oturumda yalnızca AGENTS.md ile roadmap, progress, architecture, decisions ve known_issues belgeleri oluşturuldu.

## Son doğrulama

Proje kökünde `.\venv\Scripts\python.exe -B -m pytest tests -q -rs -p no:cacheprovider --tb=no` çalıştırıldı. 974 geçti, 0 başarısız, 6 atlandı. tests/integration altında TMDb, Open Library, Google Books, Wikidata, MusicBrainz ve yerel IMDb denemeleri kapalıydı. Canlı servisler yeniden denenmedi. İki ortam dosyasında aynı 91 değişken adı var. Git çalışma ağacında bu belgelemeden önce de değiştirilmiş ve izlenmeyen dosyalar vardı. Bunları koru.

## Geçmiş kayıtları nasıl okumalı?

Aşağıdaki sayılar aşama sonundaki toplam çevrimdışı test sayılarıdır. Kaynaklar önceki oturum raporları, bağlantılı entegrasyon belgeleri, tests dizini ve Git geçmişidir. İlk aşamalar aynı commit altında toplandığından dosya oluşturma ve güncelleme ayrımı her aşama için çıkarılamıyor. Belirtilmeyen hata, test sayısı veya canlı sonuç kayıt altına alınmamıştır. Sıradaki satır sonraki aşamayı gösterir.

| Aşama | Teslim edilen iş ve ilgili dosyalar | Doğrulama ve açık nokta |
|---|---|---|
| 1 Proje hazırlığı | Kök dizinler, requirements.txt, .gitignore, venv | Ortam çalışıyor. Tarihsel test sayısı yok. |
| 2 Kaynak hazırlığı | [Kaynaklar](data_sources.md), [sözlük](data_dictionary.md), [eşleştirme](data_mapping.md) | Kaynak raporundaki 8/9 ilk denemedir. MusicBrainz yoğunluğu daha sonra 3.10’da aşıldı. |
| 3.1 ETL iskeleti | etl/clients, extract, utils, transform, load ve pipeline.py | Klasörler mevcut. Dönüşüm ve yükleme iskelet. |
| 3.2 Yapılandırma | etl/config.py, .env, .env.example, tests/test_config.py | Merkezi ortam okuma ve doğrulama mevcut. Boş ayarlar sorun listesinde. |
| 3.3 HTTP | etl/clients/base_client.py, tests/test_base_client.py | Oturum, URL, timeout, JSON ve HTTP kontrolleri güncel testlerde. |
| 3.4 Dayanıklılık | etl/utils altındaki exceptions, retry, rate_limiter, logger, security ve file_utils, ilgili testler ve [log belgesi](error_handling_and_logging.md) | Güvenli hata sınıfları, hız sınırı, geri çekilme, log rotasyonu ve atomik JSON. Ayrı tarihsel sayı yok. |

## Kaynak entegrasyonları

Aşağıda istemci dosyaları etl/clients, extractor ve smoke dosyaları etl/extract, testler tests ile tests/integration altındadır. Her kaynağın testleri kendi adını taşır. Önceden boş dosyaların doldurulması geliştirme olarak kaydedildi.

### 3.5 — [TMDb](tmdb_integration.md)

tmdb_client.py ve tmdb_extractor.py ile film, kişi, tür, şirket ve liste toplama geliştirildi. tmdb_smoke.py ve test_tmdb_live.py doğrulama akışını içerir. Önceki raporda canlı kontrol geçti. Ayrı test toplamı ve hata kaydı yok. Sağlayıcı atıfları yayın öncesi incelenecek.

### 3.6 — [IMDb](imdb_integration.md)

imdb_extractor.py, _imdb_dataset.py, _imdb_index.py ve imdb_smoke.py yerel Basics/Ratings arşivlerini parça parça okur ve tconst ile ilişkilendirir. test_imdb_local.py gerçek dosya koşusu geçti. 3.7 başlangıcında 515 test geçiyordu. Geçici dizin kullanımı büyük arşivlerde disk gerektirir. Kaynaklar arası birleşim yapılmadı.

### 3.7 — [Open Library](open_library_integration.md)

open_library_client.py ve open_library_extractor.py geliştirildi. isbn_utils.py, open_library_identifiers.py, open_library_smoke.py ve kaynak testleri eklendi. Config, ortamlar ve test altyapısı genişletildi. 737 geçti, 3 atlandı. Ağ engelli koşu geçti. İlk canlı test iki geçerli Pride and Prejudice adayı nedeniyle başarısız oldu. Kontrol düzeltildi, ilgili bileşenler ayrı doğrulandı. Üç süreçte 10/15 deneme, 9 başarılı yanıt ve bir kontrollü yönlendirme. Düzeltilmiş tam canlı koşu açık.

### 3.8 — [Google Books](google_books_integration.md)

google_books_client.py ve google_books_extractor.py geliştirildi. google_books_identifiers.py, google_books_smoke.py ve testler eklendi. Config, ortamlar ve test yapılandırması güncellendi. Volume, ISBN adayları, profiller ve sayfalama çalışıyor. Erken logger oluşturma Windows testini etkiledi, işlem anına taşındı. 885 geçti, 4 atlandı. Ağ engelli koşu geçti. Canlı 7/15 deneme başarılı. Aynı Dune Volume için arama 722, detay 720 sayfa verdi. Türkçe filtresindeki farklı diller işaretleniyor.

### 3.9 — [Wikidata](wikidata_integration.md)

wikidata_client.py ve wikidata_extractor.py geliştirildi. wikidata_identifiers.py, wikidata_smoke.py ve testler eklendi. Config, ortamlar ve test yapılandırması güncellendi. Etiketler, güvenli SELECT, P144, ters sorgu ve ayrıntılı beyanlar destekleniyor. 960 geçti, 5 atlandı. Ağ engelli koşu geçti. Canlı 7/10 deneme başarılı. Q60834962 → P144 → Q190192 doğrulandı. Filmde İngilizce etiket eksikti. Eserde 1965 yıl hassasiyetinde ve üç ayrı P648 değeri vardı. Otomatik seçim yapılmadı.

### 3.10 — [MusicBrainz](musicbrainz_integration.md) · sürüyor

musicbrainz_client.py ve musicbrainz_extractor.py geliştirildi. test_musicbrainz.py, test_musicbrainz_live.py ve teknik belge eklendi. Config, ortamlar ve entegrasyon marker dosyası güncellendi. MBID, sanatçı, kayıt, albüm grubu ve baskı araması ile detay, sayfalama ve kısmi sonuç desteği var. 14 yeni çevrimdışı test ile toplam 974. Önceki yoğunluk hatası son canlı koşuda tekrarlanmadı. İki GET ile beş Dune adayı ve bir 2021 baskısı doğrulandı. Bu gözlem kalıcı erişim garantisi sağlamaz.

Kalan işler toplu MBID, çalışma özeti, daha kapsamlı kalite ve testlerdir. Sonrasında 3.11 kapsamı özgün plan ve kullanıcı onayıyla belirlenir.
