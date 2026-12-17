# Aşama 5 — Veri tabanı ve Load

17 Aralık 2026 · **8/8 tamamlandı.** [Sonuçlar](mongodb_load.md) · Kullanıcı görev kaydını güncellemeyi ve 5.4–5.8'in tamamını sırayla uygulamayı onayladı. Yerel cinenexus ile sınırlı. Gerçek örnek için sınırlı TMDb ve Wikidata sorgularına izin verildi. TMDb ve IMDb yanıtları bellekte kalır.

## Görevin amacı

Doğrulanmış ve saklama izni bulunan alanları tekrar çalıştırılabilir biçimde MongoDB'ye aktarmak. [Yol haritası](roadmap.md) · [Şema](mongodb_schema.md)

## Öğrenilecek teknik kavramlar

PyMongo istemci ömrü, BSON doğrulama, ObjectId referansları, kısmi benzersiz indeksler, güvenli güncelleme, idempotent ETL ve hata sonrası yeniden çalıştırma.

## Alt görevler

- [x] 5.1 — MongoDB içerisinde CineNexus veri tabanını oluştur.
- [x] 5.2 — Collection yapılarını tasarla.
- [x] 5.3 — Veri tabanı şemasını belirle.
- [x] 5.4 — PyMongo ile bağlantıyı kur.
- [x] 5.5 — İşlenen verileri MongoDB'ye kaydet.
- [x] 5.6 — Benzersiz kayıt ve indeks yapılarını oluştur.
- [x] 5.7 — Veri güncelleme mekanizmasını geliştir.
- [x] 5.8 — ETL sürecini otomatik çalıştırılabilir hale getir.

## Kullanıcının gerçekleştireceği işlemler

Sonuç raporunu ve istenirse Compass'ta koleksiyonları inceler. Bir sonraki aşamaya geçişe karar verir.

## Codex'in gerçekleştireceği işlemler

Bağlantıyı, 18 doğrulayıcıyı, izinli veri aktarımını, indeksleri, güncelleme ve tek komutlu ETL'yi uygular. Aşama 4.10 uygunluk kontrolünü ve kaynak izinlerini korur. Mevcut kullanıcı kayıtlarını silmez. Canlı çağrıları sınırlar ve sayar.

## Değiştirilebilecek dosyalar

etl/load, etl/pipeline.py, gerektiğinde kaynak ve yapılandırma yardımcıları, ilgili tests dosyaları, Türkçe kullanım ve proje hafızası belgeleri. Yerel cinenexus üzerinde onaylı doğrulayıcı, kayıt ve indeks işlemleri.

## Test senaryoları

Sentetik çevrimdışı testler, bağlantı hataları, gerçek sınırlı örnek, eksik ve izinsiz veri reddi, referanslar, tekrarlı çalıştırma, güncelleme ve indeks doğrulaması. Tam test paketi, derleme, bağımlılık ve Git kapsamı.

## Tamamlanma kriterleri

Her adım ayrı doğrulanır. Testler, kayıt sayıları, canlı denemeler ve açık konular raporlanır. Yükleme uygunluğu doğrulanmadan veri kaydedilmez.

## Kullanıcı onayı gerektiren işlemler

Aşama 6 ve sonrası, planlı arka plan hizmeti, dış veritabanları, silme, commit ve push kapsam dışıdır.
