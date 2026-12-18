# Güncel aşama 5 — Veri tabanı ve gerçek katalog

18 Aralık 2026 · Kullanıcı 5. aşamaya dönüşü, görev kaydının değiştirilmesini, gerçek verilerin toplanmasını ve yerel MongoDB'ye yüklenmesini onayladı. [Önceki aşamalar](progress.md)

**8/8 tamamlandı.** [Testler ve gerçek sayılar](progress.md) · [Kullanım](mongodb_load.md) · [Sınırlamalar](known_issues.md)

## Görevin amacı

Üç filmlik örnek sınırını kaldırmak, mevcut verileri koruyarak IMDb arşivlerinden oyuncuları, yönetmenleri, film bilgilerini ve doğrulanabilen isteğe bağlı kitap ve müzik bağlantılarını yüklemek. Katalog API'si ve arayüzde kullanımını doğrulamak.

## Öğrenilecek teknik kavramlar

Akışta TSV işleme, kaynak lisansları, kimlikle eşleştirme, kısmi benzersiz indeks, toplu yazma, tekrarlanabilir güncelleme ve kesintiden sonra devam.

## Alt görevler

- [x] 5.1 — MongoDB içerisinde CineNexus veri tabanını oluştur.
- [x] 5.2 — [Collection yapılarını tasarla.](mongodb_collections.md)
- [x] 5.3 — [Veri tabanı şemasını belirle.](mongodb_schema.md)
- [x] 5.4 — PyMongo ile bağlantıyı kur.
- [x] 5.5 — İşlenen verileri MongoDB'ye kaydet.
- [x] 5.6 — Benzersiz kayıt ve indeks yapılarını oluştur.
- [x] 5.7 — Veri güncelleme mekanizmasını geliştir.
- [x] 5.8 — [ETL sürecini otomatik çalıştırılabilir hale getir.](mongodb_load.md)

## Kullanıcının gerçekleştireceği işlemler

Yerel kataloğu incelemek. Kişisel kullanım dışına çıkmadan önce hakları ve onayları yeniden değerlendirmek.

## Codex'in gerçekleştireceği işlemler

Mevcut koleksiyonları ve ilişkileri incele. IMDb arşivlerini ve izinli açık kaynakları kullan. Doğrulanmış kimlikleri koru. Kitap ve müziği isteğe bağlı tut. Oyuncuları ve yönetmenleri bağla. Kademeli yükle, say ve test et. İzinleri ve sınırlamaları belgele.

## Değiştirilebilecek dosyalar

ETL ve ilgili testler, katalogla ilgili backend ve frontend uyarlamaları, proje hafızası ve kılavuzlar. Git dışında kalan yerel arşivler ve işleme çıktıları.

## Test senaryoları

Eksik ve hatalı ilişki ayrımı, farklı kimliklerle kişi kaydı, gerçek arşivler, sınırın aşılması, kademeli yazım, indeksler, güncelleme ve yeniden başlatma, referans bütünlüğü, arama, detay, tam çevrimdışı testler ve tarayıcı.

## Tamamlanma kriterleri

Örnek sınırı kalkmalı, isteğe bağlı alanları eksik filmler kabul edilmeli, doğrulanmış oyuncular görüntülenebilmeli. Ölçek hedefleri 10.000 film, 30.000 oyuncu, 3.000 yönetmen, 1.000 kitap, 2.000 film müziği. Gerçek sayıları, açık kalan hedefleri ve test sonuçlarını bildir.

## Kullanıcı onayı gerektiren işlemler

Üyelik verilerine müdahale, veri silme, yayınlama, yeni kaynak yetkisi veya ücretli erişim, commit, push, yeni görev talimatı ve sonraki aşama bu onayın dışında.
