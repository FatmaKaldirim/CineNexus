# CineNexus güncel görevi

## Güncel aşama numarası

**3.10 — MusicBrainz** · İlk sürüm mevcut. **Kalan işler için kullanıcı onayı bekleniyor.**

[Yol haritası](roadmap.md) · [İlerleme](progress.md) · [Çalışma kuralları](../AGENTS.md)

## Görevin amacı

Mevcut MusicBrainz arama ve tekil detay toplama işlevlerini koruyarak birden fazla MusicBrainz kimliğini (MBID) kontrollü biçimde işlemek ve sonuçların güvenilirliğini raporlamak.

## Öğrenilecek teknik kavramlar

MBID ile kayıt kimliği, toplu sorgulama, tekrar kontrolü, istek bütçesi, hız sınırı, kısmi başarı, veri kalitesi ve sentetik HTTP testleri.

## Alt görevler

Kutular tamamlanma durumunu gösterir. Açık görevler henüz onaylanmadı.

- [x] Arama, MBID detayları, aday toplama ve sınırlı canlı doğrulama. Önceki çalışma kaydı [entegrasyon belgesinde](musicbrainz_integration.md).
- [ ] Toplu MBID sorgulamasını ekle.
- [ ] Toplu çalışma özetini oluştur.
- [ ] Kaynağa özgü kalite kontrollerini genişlet.
- [ ] Kapsamlı çevrimdışı testleri yaz ve çalıştır. Sonuçları ve açık sorunları belgele.

## Kullanıcının gerçekleştireceği işlemler

Uygulanacak görevleri açıkça belirtip onayla. Aşama sonu raporunu incele ve sonraki aşamaya geçiş kararını ver.

## Codex'in gerçekleştireceği işlemler

Yalnızca bu belgede yer alan ve kullanıcının açıkça onayladığı işleri gerçekleştir. Başlamadan önce onaylı alt görevleri sırayla listele. Tamamlananları işaretle, test sonuçlarını kaydet, Türkçe rapor sun ve dur. Kısmi onayda diğer görevleri beklet.

## Değiştirilebilecek dosyalar

Onaylanan alt görevin gerektirdiği ölçüde aşağıdaki dosyalar kapsam içindedir.

- `etl/clients/musicbrainz_client.py`
- `etl/extract/musicbrainz_extractor.py`
- `tests/test_musicbrainz.py`
- `docs/musicbrainz_integration.md`
- `docs/current_task.md`, `docs/progress.md`, `docs/roadmap.md` ve `docs/known_issues.md` içinde durum ve sonuç kayıtları

## Test senaryoları

- Geçerli, geçersiz ve yinelenen MBID girdilerinde gönderilen istekleri say. Geçersiz girdiler istek oluşturmamalı.
- Başarılı ve hatalı kayıtları aynı grupta işle. Başarılı sonuçlar korunmalı ve özet gerçek sayılarla eşleşmeli.
- Sentetik 503 yanıtında tekrarların hız ve deneme bütçesine dahil olduğunu doğrula. Bütçe dolunca gönderim durmalı.
- Eksik başlık, sanatçı bilgisi ve medya alanlarını denetle. Kaynak değerleri korunmalı.
- Önce MusicBrainz testlerini, sonra tüm çevrimdışı testleri çalıştır. Atlanan entegrasyonları ayrı raporla.

## Tamamlanma kriterleri

Tüm alt görevler doğrulanmalı, gerekli testler başarıyla tamamlanmalı, önceki özellikler korunmalı ve sonuçlar ilerleme dosyalarına işlenmeli. Eksik kalan iş varsa 3.10 açık kalır.

## Kullanıcı onayı gerektiren işlemler

- Açık görevlerin uygulanması, kapsamın genişletilmesi ve listelenmeyen dosyaların değiştirilmesi.
- Yeni canlı API çağrıları ve sonraki aşamaya geçiş.
- 3.12 sonrasında yeni görev talimatı oluşturulması veya mevcut talimatların değiştirilmesi. Talimat düzenleme izni uygulama onayı yerine geçmez.

3.12’den itibaren öğretici modda her alt görevi ayrı açıkla. Kullanıcı uygulamayı tamamlayana kadar bekle ve sonucu birlikte incele.
