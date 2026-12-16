# 4.10 — Veri Doğruluğunun Kontrol Edilmesi

17 Aralık 2026 · Kullanıcı 25 görevi, uygulamayı ve hafıza güncellemesini onayladı. [4.9 kaydı](provider_matching.md)

## Amaç ve öğrenilecek kavramlar
Birleşik katalogda kimlik, alan, kaynak ve referans bütünlüğünü sınamak. Pandas, NumPy, IQR, hata sınıfları ve aktarım öncesi uygunluk.

## Alt görevler
- [x] 1. Mevcut veri yapılarının incelenmesi
- [x] 2. Merkezi veri doğrulama modülünün geliştirilmesi
- [x] 3. Zorunlu alanların kontrol edilmesi
- [x] 4. Veri tiplerinin doğrulanması
- [x] 5. Sayısal değer aralıklarının kontrol edilmesi
- [x] 6. Tarih formatlarının ve mantıksal tutarlılığın kontrolü
- [x] 7. Benzersiz kimliklerin doğrulanması
- [x] 8. Tekrarlanan kayıtların kontrol edilmesi
- [x] 9. TMDb ve IMDb eşleşmelerinin doğrulanması
- [x] 10. Film, oyuncu ve yönetmen ilişkilerinin doğrulanması
- [x] 11. Kitap uyarlamalarının doğrulanması
- [x] 12. Film müziklerinin doğrulanması
- [x] 13. Dijital yayın platformlarının doğrulanması
- [x] 14. İlişkisel bütünlük ve sahipsiz kayıt kontrolleri
- [x] 15. Pandas ve NumPy ile aykırı değer analizi
- [x] 16. Veri kalitesi metriklerinin hesaplanması
- [x] 17. Hataların önem seviyelerine göre sınıflandırılması
- [x] 18. Hatalı kayıtların ayrı değerlendirilmesi
- [x] 19. MongoDB'ye aktarım öncesi uygunluk kontrolü
- [x] 20. Otomatik veri kalitesi raporunun oluşturulması
- [x] 21. Çalıştırılabilir doğrulama modülünün hazırlanması
- [x] 22. Otomatik testlerin yazılması ve çalıştırılması
- [x] 23. Gerçek verilerle doğrulama
- [x] 24. Teknik dokümantasyon ve kalıcı hafızanın güncellenmesi
- [x] 25. Aşama sonu sonuç raporunun hazırlanması

## Sorumluluklar ve dosyalar
Codex etl/transform/validation.py, validation_runner.py, tests/test_validation.py ve ilgili Türkçe proje belgelerini günceller. Kullanıcı raporu değerlendirir.

## Testler ve tamamlanma
Geçerli ve bozuk sentetik kayıtlar, yerel gerçek IMDb örneği, tam paket, ağ engelli tekrar, derleme, bağımlılık ve Git kontrolleri. Bulgular, kapsam ve atlanan testler raporlanır. Veriyi değiştirmeden yalnız toplu özet yazılır.

## Ayrı kullanıcı onayı
Aşama 5, MongoDB yazımı, commit ve push kapsam dışıdır.
