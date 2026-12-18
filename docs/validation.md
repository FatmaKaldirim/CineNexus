# 4.10 — Veri doğruluğu · 17 Aralık 2026

## Çalıştırma

Proje kökünde, ağ bağlantısı ve MongoDB gerektirmeden çalışır.

```powershell
.\venv\Scripts\python.exe -m etl.transform.validation_runner --source imdb --limit 10 --dry-run
.\venv\Scripts\python.exe -m etl.transform.validation_runner --source imdb --limit 10 --json
.\venv\Scripts\python.exe -m etl.transform.validation_runner --source local --limit 4 --dry-run
.\venv\Scripts\python.exe -m pytest tests/test_validation.py -q
```

İlk kip yerel Basics ve Ratings arşivlerini 10 sabit IMDb kimliğiyle tarar. İkinci komut yalnız toplu özeti data/processed/validation altında benzersiz adla saklar. Son örneklem kipi varsa yerel TMDb movie.json dosyasını IMDb ile eşleştirir. Boş katalog engellenir. Komut satırı yalnız filmleri inceler. İlişkiler için bellekteki dönüşüm sonuçlarını doğrudan kullan.

```python
from etl.transform.validation import validate

result = validate(
    catalogue["movies"],      # merge_movies
    people=people_graph,      # build_relationships
    books=book_graph,         # match_books
    music=music_graph,        # match_soundtracks
    platforms=provider_graph, # match_providers
)
print(result["report"])
```

## Kurallar

- Film başlığı, film anahtarı ve en az bir kaynak kimliği zorunludur. Mevcut IMDb ve TMDb kimlikleri benzersiz olmalıdır. Aynı anahtarı paylaşan ilk satır da reddedilir. Güvenilir eşleşmede karar, kimlik kanıtı ve kaynaklar karşılaştırılır. Tek kaynaklı IMDb filmi kendi anahtarıyla geçerlidir.
- Puan aralığı 0–10, süre pozitif tam sayı, yıl 1–9999, oy ve parasal değerler negatif olmayan 64 bit işaretli tam sayılardır. Varsa tarih YYYY-MM-DD biçiminde geçerli olmalı ve yıl alanıyla uyuşmalıdır. Bilinmeyen isteğe bağlı değerler doldurulmaz.
- Oyuncu, ekip ve yönetmen rolleri kişi ve film dizinleriyle karşılaştırılır. Uyarlamalar için eser, P144 kanıtı, baskı ve yazar bağlantıları kontrol edilir. Müzikte film, albüm, baskı, kayıt, parça sırası ve Spotify referansları ayrı denetlenir. Platform tekliflerinde gözlem, sağlayıcı, bölge ve erişim tipi karşılaştırılır. Bir film ve bölge için yalnız bir güncel gözlem kabul edilir.
- En az sekiz geçerli süre, bütçe veya gelir değerinde Pandas serisi ve NumPy yüzdelikleri kullanılır. Q1 − 1,5 × IQR ile Q3 + 1,5 × IQR dışındaki değerler uyarı üretir. Bu seçim küçük örneklerde otomatik silmeyi önler. Para birimleri farklıysa karşılaştırılabilir gruplar ayrı çalıştırılmalıdır.

## Sonuçları yorumlama

| Durum | Anlam |
|---|---|
| blocked | Kritik yapı sorunu, satır hatası ya da çalıştırıcıda eksik veya dışlanan film |
| partial | Zorunlu kişi veya platform grafiği eksik. 18 Aralık 2026 itibarıyla kitap ve müzik isteğe bağlıdır. Gönderilen ilişkilerin kanıtı yine denetlenir. Toplu IMDb profili platform grafiği gerektirmez. |
| review | Kapsam mevcut, değerlendirilmesi gereken uyarı var |
| ready | Verilen örnek tüm bu kuralları geçti |

Öncelik tablodaki sıradır. Yalnız ready durumunda hazır bayrağı açılır. Bu kontrol kaynakların doğruluğunu, tüm filmlerin kapsandığını veya BSON uyumluluğunu garanti etmez. MongoDB bağlantısı ve yazma işlemi yoktur.

findings bölüm, sıfır tabanlı satır sırası, kod ve önem düzeyini taşır. rejected, review ve clean ayrık satır konumlarıdır. Birden fazla hata tek satırı yalnız bir kez reddeder. clean_pct temiz satır sayısının kontrol edilen satır sayısına oranıdır. Boş örneklemde oran tanımsızdır. Grafik düzeyindeki uyarılar satır yüzdesinden bağımsızdır. Ana dizinler referans kontrolünde kullanılır. Tüm varlıkların her özelliği sayaca dahil edilmez. Ham alanlar ve satır konumları JSON raporuna yazılmaz.

## Doğrulama sonuçları

43 odaklı test geçti. Tam pakette ve ağ engelli tekrarda ayrı ayrı 1.376 geçti, 0 başarısız, 7 atlandı. Altı canlı API testi ve bir yerel IMDb entegrasyon testi varsayılan koşuda kapalıydı. compileall, pip check ve git diff --check geçti. Ortam dosyalarındaki 94 değişken adı eşleşti.

Yerel IMDb arşivlerinden 10 film iki kez kontrol edildi. 10 temiz, 0 ret, 0 uyarı. Son kontrol 16 Aralık 2026 22.35 UTC, Türkiye saatiyle 17 Aralık 01.35. İlk toplu kayıt data/processed/validation/summary_693009eb52ed46978187189f822fa3f4.json dosyasında, son koşu yazmasız aynı sonucu verdi. Gerçek örnekte kişi, kitap, müzik ve platform grafikleri bulunmadığından durum partial ve ready=false. Bu dört grup sentetik girdilerle mevcut dönüşüm modülleri üzerinden sınandı. Canlı API çağrısı yapılmadı.
