# CineNexus yol haritası

18 Aralık 2026 · [İlerleme](progress.md) · [Açık sorunlar](known_issues.md)

İşaretli kutu tamamlanan kapsamı gösterir. Açık kutuların durumu metinde belirtilir. Numaralar kullanıcı geçmişinden alınmıştır. Özgün planın doğrulanmayan bölümleri için numara atanmadı.

## Aşamaları uygulama kuralı

[Onay protokolünü](../AGENTS.md) izle. Mevcut numaraları, alt görevleri ve sıralarını koru. Aşamaları birleştirme veya atlama. Her oturumda yalnızca açıkça onaylanan aşamanın alt görevlerini başlamadan önce listele. Sırayla ilerle ve biten görevleri işaretle. Gerekli testler başarıyla tamamlanana kadar aşamayı açık tut. Sonuç raporunu sunup dur. Sonraki aşama için açık onay bekle.

Uygulamalı eğitim kullanıcı kararıyla ertelendi. Kullanıcı açıkça uygulama istediğinde Codex kodu, testleri ve Türkçe belgeleri tamamlar. Yalnızca hafıza hazırlığı istendiğinde görev kaydını hazırla ve VS Code için başlangıç komutu ver. Her aşama için ayrı kullanıcı onayı gerekir.

## Hazırlık

- [x] 1 — Proje hazırlığı. Çalışma dizini, geliştirme ortamı ve Git temeli.
- [x] 2 — Veri kaynaklarının hazırlanması. 1’e bağlı. Erişim araştırması, örnek sorgular, sözlük ve eşleştirme taslağı. Kaynak denemeleri ile üretim entegrasyonlarını ayrı değerlendir.

## 3 — Veri toplama – Extract

- [ ] Kaynak toplama. Aşağıdaki iki doğrulama açık.
  - [x] 3.1 — ETL klasör ve dosya iskeleti.
  - [x] 3.2 — Merkezi Config ve ortam yönetimi. 3.1’e bağlı.
  - [x] 3.3 — Ortak HTTP istemcisi. 3.2’ye bağlı.
  - [x] 3.4 — Hata, log, retry ve hız kontrolü. 3.3 üzerine kurulu.
  - [x] 3.5 — TMDb film, kişi ve listeleri. Ortak HTTP altyapısı.
  - [x] 3.6 — IMDb yerel arşivlerini Pandas ile parçalı okuma. Yerel dosya ve yapılandırma gerekir.
  - [x] 3.7 — Open Library eser, baskı, yazar ve ISBN toplama. Kod tamamlandı. Tam canlı tekrar açık.
  - [x] 3.8 — Google Books Volume ve ISBN adayları. 3.7 ISBN yardımcılarını kullanır.
  - [x] 3.9 — Wikidata SELECT şablonları ve açık ilişkiler. HTTP altyapısını kullanır.
  - [x] 3.10 — MusicBrainz. Ortak HTTP altyapısına bağlı. Tam çevrimdışı koşuda 1.021 test geçti, 6 test atlandı.
    - [x] Arama, MBID detayları, aday toplama ve sınırlı canlı doğrulama.
    - [x] Toplu MBID sorgulaması.
    - [x] Toplu çalışma özeti.
    - [x] Kaynağa özgü kalite kontrolleri.
    - [x] Kapsamlı çevrimdışı testler ve sonuç kaydı.
  - [x] 3.11 — Spotify API Entegrasyonu ve Film Müziklerinin İlişkilendirilmesi
    - [x] Proje hafızasını ve kapsamı güncelle.
    - [x] Resmî erişim koşullarını ve Client Credentials akışını doğrula.
    - [x] SpotifyClient arama ve detay metotlarını geliştir.
    - [x] SpotifyExtractor kaynak alanlarını ve eksik verileri yönet.
    - [x] Film müziği adaylarını ve ISRC kanıtını ayır.
    - [x] Spotify bağlantılarını tür ve kimlikle denetle.
    - [x] Config ve ortam ayarlarını doğrula.
    - [x] Çevrimdışı testleri ve regresyon kontrollerini çalıştır.
    - [x] Dört film için sınırlı canlı doğrulama yap ve sonucu kaydet.
    - [x] Türkçe teknik belgeyi oluştur.
    - [x] Sonuçları proje hafızasına işle.
  - [ ] Film yorumlarının kapsamını doğrula.
  - [ ] Ham veri arşivleme kapsamını ve izinlerini doğrula.

## 4 — Veri temizleme ve entegrasyon – Transform

- [x] 4.1 — Pandas ile Verilerin İncelenmesi. [Sonuçlar](data_profiling.md)
  - [x] 1. MEVCUT PROJE DURUMUNU İNCELE
  - [x] 2. VERİ KAYNAKLARININ MEVCUT DURUMUNU BELİRLE
  - [x] 3. PANDAS İNCELEME ALTYAPISINI GELİŞTİR
  - [x] 4. DATAFRAME YAPILARINI İNCELE
  - [x] 5. FİLM VERİLERİNİ İNCELE
  - [x] 6. OYUNCU VE YÖNETMEN VERİLERİNİ İNCELE
  - [x] 7. KİTAP VERİLERİNİ İNCELE
  - [x] 8. FİLM MÜZİĞİ VERİLERİNİ İNCELE
  - [x] 9. YAYIN PLATFORMU VERİLERİNİ İNCELE
  - [x] 10. VERİ KALİTESİ PROFİLİ OLUŞTUR
  - [x] 11. ÇALIŞTIRILABİLİR İNCELEME MODÜLÜ OLUŞTUR
  - [x] 12. TESTLERİ HAZIRLA
  - [x] 13. TEKNİK DOKÜMANTASYON
  - [x] 14. KALICI PROJE HAFIZASINI GÜNCELLE
  - [x] 15. AŞAMA SINIRLARI
  - [x] 16. SONUÇ RAPORU

- [x] 4.2 — Eksik Verilerin Tespit Edilmesi ve Yönetilmesi. [Sonuçlar](missing_data_management.md)
  - [x] 1. MEVCUT PROJE DURUMUNU İNCELE
  - [x] 2. EKSİK DEĞER TÜRLERİNİ BELİRLE
  - [x] 3. EKSİK VERİ YÖNETİM STRATEJİSİNİ OLUŞTUR
  - [x] 4. VERİ TEMİZLEME MODÜLÜNÜ GELİŞTİR
  - [x] 5. TMDB FİLM VERİLERİNDEKİ EKSİKLİKLERİ YÖNET
  - [x] 6. IMDB VERİLERİNDEKİ EKSİKLİKLERİ YÖNET
  - [x] 7. OYUNCU VE YÖNETMEN VERİLERİNDEKİ EKSİKLİKLERİ YÖNET
  - [x] 8. KİTAP VERİLERİNDEKİ EKSİKLİKLERİ YÖNET
  - [x] 9. FİLM MÜZİĞİ VERİLERİNDEKİ EKSİKLİKLERİ YÖNET
  - [x] 10. YAYIN PLATFORMU VERİLERİNDEKİ EKSİKLİKLERİ YÖNET
  - [x] 11. ZORUNLU VE İSTEĞE BAĞLI ALANLARI TANIMLA
  - [x] 12. TEMİZLEME RAPORLARI OLUŞTUR
  - [x] 13. ÇALIŞTIRILABİLİR TEMİZLEME MODÜLÜ OLUŞTUR
  - [x] 14. OTOMATİK TESTLERİ HAZIRLA
  - [x] 15. GERÇEK VERİLERLE DOĞRULAMA
  - [x] 16. TEKNİK DOKÜMANTASYON
  - [x] 17. KALICI PROJE HAFIZASINI GÜNCELLE
  - [x] 18. AŞAMA SINIRLARI
  - [x] 19. SONUÇ RAPORU

- [x] 4.3 — Tekrarlanan Kayıtların Temizlenmesi [Sonuçlar](deduplication.md)
  - [x] 1. MEVCUT PROJE DURUMUNU İNCELE
  - [x] 2. TEKRARLANAN KAYIT TÜRLERİNİ BELİRLE
  - [x] 3. PANDAS İLE TEKRAR TEMİZLEME ALTYAPISINI GELİŞTİR
  - [x] 4. TMDB VERİLERİNDEKİ TEKRARLARI TEMİZLE
  - [x] 5. IMDB VERİLERİNDEKİ TEKRARLARI TEMİZLE
  - [x] 6. KİTAP VERİLERİNDEKİ TEKRARLARI TEMİZLE
  - [x] 7. FİLM MÜZİĞİ VERİLERİNDEKİ TEKRARLARI TEMİZLE
  - [x] 8. YAYIN PLATFORMU VERİLERİNDEKİ TEKRARLARI TEMİZLE
  - [x] 9. ÇELİŞKİLİ TEKRARLARIN YÖNETİMİNİ GELİŞTİR
  - [x] 10. TEKRAR TEMİZLEME RAPORLARINI OLUŞTUR
  - [x] 11. ÇALIŞTIRILABİLİR TEMİZLEME MODÜLÜ
  - [x] 12. OTOMATİK TESTLERİ HAZIRLA
  - [x] 13. GERÇEK VERİLERLE DOĞRULAMA
  - [x] 14. TEKNİK DOKÜMANTASYON
  - [x] 15. KALICI PROJE HAFIZASINI GÜNCELLE
  - [x] 16. AŞAMA SINIRLARI VE SONUÇ RAPORU
- [x] 4.4 — Tarih ve Sayısal Veri Formatlarının Standartlaştırılması [Sonuçlar](data_normalization.md)
  - [x] 1. MEVCUT PROJE DURUMUNU İNCELE
  - [x] 2. ORTAK VERİ FORMATLARINI TANIMLA
  - [x] 3. NORMALİZASYON MODÜLÜNÜ GELİŞTİR
  - [x] 4. METİNSEL VERİLERİ STANDARTLAŞTIR
  - [x] 5. TARİH VE SAAT FORMATLARINI STANDARTLAŞTIR
  - [x] 6. SAYISAL VERİLERİ STANDARTLAŞTIR
  - [x] 7. PUAN VE OY SAYISI FORMATLARINI STANDARTLAŞTIR
  - [x] 8. BÜTÇE VE GİŞE VERİLERİNİ STANDARTLAŞTIR
  - [x] 9. SÜRE BİRİMLERİNİ STANDARTLAŞTIR
  - [x] 10. KAYNAK KİMLİKLERİNİ STANDARTLAŞTIR
  - [x] 11. DİL VE ÜLKE KODLARINI STANDARTLAŞTIR
  - [x] 12. URL VE GÖRSEL REFERANSLARINI STANDARTLAŞTIR
  - [x] 13. LİSTE VE İÇ İÇE VERİLERİ STANDARTLAŞTIR
  - [x] 14. KAYNAK BAZLI NORMALİZASYON PROFİLLERİ OLUŞTUR
  - [x] 15. NORMALİZASYON RAPORLARI OLUŞTUR
  - [x] 16. ÇALIŞTIRILABİLİR NORMALİZASYON MODÜLÜ
  - [x] 17. OTOMATİK TESTLERİ HAZIRLA
  - [x] 18. GERÇEK VERİLERLE DOĞRULAMA
  - [x] 19. TEKNİK DOKÜMANTASYON
  - [x] 20. KALICI PROJE HAFIZASINI GÜNCELLE
  - [x] 21. AŞAMA SINIRLARI VE SONUÇ RAPORU

- [x] 4.5 — TMDb ve IMDb Kayıtlarının Ortak ID Üzerinden Eşleştirilmesi [Sonuçlar](movie_matching.md)
  - [x] 1. MEVCUT PROJE DURUMUNU İNCELE
  - [x] 2. ORTAK FİLM KİMLİĞİ SİSTEMİNİ BELİRLE
  - [x] 3. EŞLEŞTİRME MODÜLÜNÜ GELİŞTİR
  - [x] 4. EŞLEŞTİRME ÖNCELİKLERİNİ BELİRLE
  - [x] 5. EŞLEŞME DURUMLARINI TANIMLA
  - [x] 6. FİLM BİRLEŞTİRME MODÜLÜNÜ GELİŞTİR
  - [x] 7. ALAN BAZLI KAYNAK ÖNCELİKLERİNİ BELİRLE
  - [x] 8. KAYNAK ÇELİŞKİLERİNİ YÖNET
  - [x] 9. EŞLEŞMEYEN FİLMLERİ YÖNET
  - [x] 10. BÜYÜK IMDB VERİ SETLERİYLE BELLEK DOSTU ÇALIŞ
  - [x] 11. BİRLEŞİK FİLM VERİLERİNİN DOĞRULAMASINI YAP
  - [x] 12. EŞLEŞTİRME VE BİRLEŞTİRME RAPORLARI OLUŞTUR
  - [x] 13. ÇALIŞTIRILABİLİR EŞLEŞTİRME MODÜLÜ OLUŞTUR
  - [x] 14. OTOMATİK TESTLERİ HAZIRLA
  - [x] 15. GERÇEK FİLMLERLE DOĞRULAMA
  - [x] 16. TEKNİK DOKÜMANTASYON
  - [x] 17. KALICI PROJE HAFIZASINI GÜNCELLE
  - [x] 18. AŞAMA SINIRLARI
- [x] 4.6 — Film, Oyuncu ve Yönetmen İlişkilerinin Oluşturulması [Sonuçlar](movie_person_relationships.md)
  - [x] 1. MEVCUT PROJE DURUMUNU İNCELE
  - [x] 2. FİLM VE KİŞİ VERİ MODELİNİ BELİRLE
  - [x] 3. KİŞİ KİMLİĞİ SİSTEMİNİ OLUŞTUR
  - [x] 4. KİŞİ PROFİLİ VERİ MODELİNİ GELİŞTİR
  - [x] 5. FİLM-OYUNCU İLİŞKİLERİNİ OLUŞTUR
  - [x] 6. FİLM-YÖNETMEN İLİŞKİLERİNİ OLUŞTUR
  - [x] 7. DİĞER FİLM EKİBİ İLİŞKİLERİNİ KORU
  - [x] 8. İLİŞKİ OLUŞTURMA MODÜLÜNÜ GELİŞTİR
  - [x] 9. KİŞİLERİN TEKRARLANMASINI ÖNLE
  - [x] 10. FİLMOGRAFİ ALTYAPISINI OLUŞTUR
  - [x] 11. İLİŞKİ BÜTÜNLÜĞÜNÜ KONTROL ET
  - [x] 12. GELECEKTEKİ ANALİZLER İÇİN VERİ ALANLARINI HAZIRLA
  - [x] 13. PERFORMANS VE TOPLU VERİ İŞLEME
  - [x] 14. İLİŞKİ KALİTE RAPORLARI OLUŞTUR
  - [x] 15. ÇALIŞTIRILABİLİR İLİŞKİ MODÜLÜ OLUŞTUR
  - [x] 16. OTOMATİK TESTLERİ HAZIRLA
  - [x] 17. GERÇEK FİLMLERLE DOĞRULAMA
  - [x] 18. TEKNİK DOKÜMANTASYON
  - [x] 19. KALICI PROJE HAFIZASINI GÜNCELLE
  - [x] 20. AŞAMA SINIRLARI
  - [x] 21. SONUÇ RAPORU

- [x] 4.7 — Kitap Uyarlamalarının Eşleştirilmesi [Sonuçlar](book_adaptation_matching.md)
  - [x] 1. MEVCUT PROJE DURUMUNU İNCELE
  - [x] 2. KİTAP VE EDEBİ ESER VERİ MODELİNİ OLUŞTUR
  - [x] 3. EDEBİ ESER VERİ ALANLARINI BELİRLE
  - [x] 4. KİTAP BASKISI VERİ MODELİNİ OLUŞTUR
  - [x] 5. YAZAR VERİ MODELİNİ OLUŞTUR
  - [x] 6. WIKIDATA İLE FİLM-UYARLAMA İLİŞKİLERİNİ BUL
  - [x] 7. OPEN LIBRARY ÜZERİNDEN ESERLERİ EŞLEŞTİR
  - [x] 8. GOOGLE BOOKS VERİLERİYLE ZENGİNLEŞTİR
  - [x] 9. EŞLEŞTİRME ÖNCELİKLERİNİ BELİRLE
  - [x] 10. FİLM-ESER İLİŞKİLERİNİ OLUŞTUR
  - [x] 11. EŞLEŞME DURUMLARINI TANIMLA
  - [x] 12. KAYNAKLAR ARASINDAKİ ÇELİŞKİLERİ YÖNET
  - [x] 13. KİTAP UYARLAMA SORGULAMA ALTYAPISINI OLUŞTUR
  - [x] 14. KALİTE VE EŞLEŞTİRME RAPORLARINI OLUŞTUR
  - [x] 15. ÇALIŞTIRILABİLİR ENTEGRASYON MODÜLÜ
  - [x] 16. OTOMATİK TESTLERİ HAZIRLA
  - [x] 17. GERÇEK FİLM VE KİTAP KAYITLARIYLA DOĞRULAMA
  - [x] 18. TEKNİK DOKÜMANTASYON
  - [x] 19. KALICI PROJE HAFIZASINI GÜNCELLE
  - [x] 20. AŞAMA SINIRLARI VE SONUÇ RAPORU
- [x] 4.8 — Film Müziklerinin Eşleştirilmesi [Sonuçlar](soundtrack_matching.md)
  - [x] 1. MEVCUT PROJE DURUMUNU İNCELE
  - [x] 2. FİLM MÜZİĞİ VERİ MODELİNİ OLUŞTUR
  - [x] 3. SOUNDTRACK ALBÜMÜ VERİ MODELİNİ GELİŞTİR
  - [x] 4. ŞARKI VE MÜZİK KAYDI VERİ MODELİNİ GELİŞTİR
  - [x] 5. SANATÇI VE BESTECİ VERİ MODELİNİ OLUŞTUR
  - [x] 6. FİLMİN BESTECİLERİNİ BELİRLE
  - [x] 7. WIKIDATA ÜZERİNDEN SOUNDTRACK İLİŞKİLERİNİ ARA
  - [x] 8. MUSICBRAINZ ÜZERİNDEN SOUNDTRACK ALBÜMLERİNİ BUL
  - [x] 9. SOUNDTRACK ALBÜMÜNDEKİ ŞARKILARI İLİŞKİLENDİR
  - [x] 10. SPOTIFY KAYITLARIYLA EŞLEŞTİR
  - [x] 11. EŞLEŞTİRME ÖNCELİKLERİNİ BELİRLE
  - [x] 12. SPOTIFY BAĞLANTILARINI HAZIRLA
  - [x] 13. FİLM-MÜZİK İLİŞKİ MODÜLÜNÜ GELİŞTİR
  - [x] 14. EŞLEŞME DURUMLARINI TANIMLA
  - [x] 15. KAYNAK ÇELİŞKİLERİNİ YÖNET
  - [x] 16. FİLM MÜZİĞİ SORGULAMA ALTYAPISINI OLUŞTUR
  - [x] 17. API KULLANIMI VE ERİŞİM KISITLAMALARI
  - [x] 18. İLİŞKİ KALİTESİ RAPORLARINI OLUŞTUR
  - [x] 19. ÇALIŞTIRILABİLİR ENTEGRASYON MODÜLÜ
  - [x] 20. OTOMATİK TESTLERİ HAZIRLA
  - [x] 21. GERÇEK FİLM MÜZİKLERİYLE DOĞRULAMA
  - [x] 22. TEKNİK DOKÜMANTASYON
  - [x] 23. KALICI PROJE HAFIZASINI GÜNCELLE
  - [x] 24. AŞAMA SINIRLARI
  - [x] 25. SONUÇ RAPORU

- [x] 4.9 — [Dijital Yayın Platformu Bilgilerinin Eşleştirilmesi](provider_matching.md)
  - [x] 1. Mevcut proje durumunu incele
  - [x] 2. TMDb Watch Providers API altyapısını doğrula
  - [x] 3. Dijital yayın platformu veri modelini oluştur
  - [x] 4. Yayın platformu profil modelini geliştir
  - [x] 5. Platform kimliklerini ve tekrarlarını yönet
  - [x] 6. Ülke ve bölge verilerini standartlaştır
  - [x] 7. İzleme seçeneklerini standartlaştır
  - [x] 8. Film-yayın platformu ilişkilerini oluştur
  - [x] 9. Pandas ile iç içe platform verilerini işle
  - [x] 10. İlişki benzersizliğini ve tekrarları yönet
  - [x] 11. Platform logolarını ve URL’leri yönet
  - [x] 12. Erişilebilirlik durumlarını tanımla
  - [x] 13. Zamana bağlı erişilebilirlik modelini oluştur
  - [x] 14. Fiyat ve abonelik bilgilerini güvenli yönet
  - [x] 15. Yayın platformu sorgulama altyapısını oluştur
  - [x] 16. Atıf ve kullanım koşullarını belgele
  - [x] 17. Performans ve toplu veri işleme
  - [x] 18. Veri kalitesi raporlarını oluştur
  - [x] 19. Çalıştırılabilir yayın platformu modülünü oluştur
  - [x] 20. Otomatik testleri hazırla
  - [x] 21. Gerçek filmlerle doğrulama
  - [x] 22. Teknik dokümantasyon
  - [x] 23. Kalıcı proje hafızasını güncelle
  - [x] 24. Aşama sınırlarını kontrol et
  - [x] 25. Sonuç raporu

- [x] 4.10 — [Veri doğruluğunu kontrol et.](validation.md)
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

## AŞAMA 5 – Veri tabanı – Load
- [x] 5.1 — MongoDB içerisinde CineNexus veri tabanını oluştur.
- [x] 5.2 — [Collection yapılarını tasarla.](mongodb_collections.md)
- [x] 5.3 — [Veri tabanı şemasını belirle.](mongodb_schema.md)
- [x] 5.4 — PyMongo ile bağlantıyı kur.
- [x] 5.5 — İşlenen verileri MongoDB'ye kaydet.
- [x] 5.6 — Benzersiz kayıt ve indeks yapılarını oluştur.
- [x] 5.7 — Veri güncelleme mekanizmasını geliştir.
- [x] 5.8 — [ETL sürecini otomatik çalıştırılabilir hale getir.](mongodb_load.md)

18 Aralık 2026 · [Aşama 5 yeniden doğrulandı](progress.md). Kişisel yerel katalogda 25.000 film, 102.521 oyuncu ve 11.593 yönetmen var.

## AŞAMA 6 – Backend geliştirme
- [x] 6.1 — FastAPI projesini oluştur.
- [x] 6.2 — MongoDB bağlantısını backend'e entegre et.
- [x] 6.3 — Film listeleme endpoint'ini oluştur.
- [x] 6.4 — Film detay endpoint'ini oluştur.
- [x] 6.5 — Oyuncu ve yönetmen endpoint'lerini oluştur.
- [x] 6.6 — Kitap ve müzik endpoint'lerini oluştur.
- [x] 6.7 — Arama fonksiyonunu geliştir.
- [x] 6.8 — Filtreleme ve sıralama fonksiyonlarını geliştir.
- [x] 6.9 — Analiz endpoint'lerini oluştur.
- [x] 6.10 — Sayfalama ve hata yönetimini geliştir.
- [x] 6.11 — [Swagger ve Postman ile test et.](backend.md)

## AŞAMA 7 – Frontend geliştirme
- [x] 7.1 — React projesini oluştur.
- [x] 7.2 — Tailwind CSS yapılandırmasını tamamla.
- [x] 7.3 — Renk paleti, tipografi ve genel arayüz tasarımını belirle.
- [x] 7.4 — Navigasyon menüsünü oluştur.
- [x] 7.5 — Ana sayfayı geliştir.
- [x] 7.6 — Film keşfetme sayfasını oluştur.
- [x] 7.7 — Film detay sayfasını oluştur.
- [x] 7.8 — Oyuncu profil sayfasını oluştur.
- [x] 7.9 — Yönetmen profil sayfasını oluştur.
- [x] 7.10 — Kitap uyarlamaları bölümünü oluştur.
- [x] 7.11 — Film müzikleri bölümünü oluştur.
- [x] 7.12 — Arama ve filtreleme arayüzünü geliştir.
- [x] 7.13 — Frontend ile backend bağlantısını kur.
- [x] 7.14 — [Mobil uyumlu tasarımı tamamla.](frontend.md)

## AŞAMA 8 – Kullanıcı üyelik sistemi
- [x] 8.1 — Kullanıcı collection yapısını oluştur.
- [x] 8.2 — Kullanıcı kayıt sistemini geliştir.
- [x] 8.3 — Kullanıcı giriş sistemini geliştir.
- [x] 8.4 — Parola hashleme mekanizmasını oluştur.
- [x] 8.5 — JWT kimlik doğrulama sistemini geliştir.
- [x] 8.6 — Kullanıcı profil sayfasını oluştur.
- [x] 8.7 — Profil düzenleme özelliğini ekle.
- [x] 8.8 — Kullanıcı ve yönetici yetkilendirmesini oluştur.
- [x] 8.9 — [Oturum ve çıkış işlemlerini geliştir.](membership.md)

## AŞAMA 9 – Kişisel sinema deneyimi ve film maratonları
- [ ] Favorilere film ekleme ve çıkarma özelliğini oluştur.
- [ ] Kişisel izleme listeleri oluştur.
- [ ] İzlendi ve izlenecek film durumlarını ekle.
- [ ] Kullanıcının izleme geçmişini oluştur.
- [ ] Film maratonları sayfasını tasarla.
- [ ] IMDb puanı en yüksek 100 film maratonunu oluştur.
- [ ] Yeni çıkan 100 film maratonunu oluştur.
- [ ] Marvel filmleri kronolojik izleme maratonunu oluştur.
- [ ] Film serilerine özel maratonlar oluştur.
- [ ] Tür ve temalara göre maratonlar oluştur.
- [ ] Kişiselleştirilebilir maraton sistemi geliştir.
- [ ] Maraton ilerleme yüzdesini hesapla.
- [ ] Tamamlanan filmleri işaretleme özelliğini ekle.
- [ ] Tamamlanan maratonlar ve başarı rozetleri oluştur.

## AŞAMA 10 – Veri analizi ve görselleştirme
- [ ] Yıllara göre film sayısını analiz et.
- [ ] Film türlerinin dağılımını analiz et.
- [ ] Ülkelere göre film üretimini analiz et.
- [ ] Bütçe ve gişe ilişkisini incele.
- [ ] IMDb ve TMDb puanlarını karşılaştır.
- [ ] Oyuncu istatistiklerini oluştur.
- [ ] Yönetmen istatistiklerini oluştur.
- [ ] Grafik kütüphanesini belirle.
- [ ] İnteraktif analiz panelini oluştur.
- [ ] Analiz paneline filtreleme özellikleri ekle.

## AŞAMA 11 – Karşılaştırma sistemleri
- [ ] Film karşılaştırma algoritmasını geliştir.
- [ ] Film puanı, türü, bütçesi ve gişe verilerini karşılaştır.
- [ ] Film karşılaştırma sayfasını oluştur.
- [ ] Oyuncu karşılaştırma sistemini geliştir.
- [ ] Yönetmen karşılaştırma sistemini geliştir.
- [ ] Filmografi ve kariyer istatistiklerini karşılaştır.
- [ ] Karşılaştırma sonuçlarını grafiklerle görselleştir.

## AŞAMA 12 – Akıllı film öneri sistemi
- [ ] Öneri sisteminde kullanılacak özellikleri belirle.
- [ ] Film türü, anahtar kelime ve açıklama verilerini hazırla.
- [ ] TF-IDF yöntemini uygula.
- [ ] Cosine Similarity ile film benzerliklerini hesapla.
- [ ] Benzer film önerileri oluştur.
- [ ] Kullanıcının favorilerine göre öneriler oluştur.
- [ ] İzleme geçmişine göre öneriler oluştur.
- [ ] Öneri sistemini web arayüzüne entegre et.
- [ ] Öneri sonuçlarının doğruluğunu değerlendir.

## AŞAMA 13 – Yapay zekâ destekli film arama
- [ ] Yapay zekâ modelini ve kullanılacak yöntemi belirle.
- [ ] Doğal dil ile arama altyapısını oluştur.
- [ ] Kullanıcı sorgularından film özelliklerini çıkar.
- [ ] Konusu tarif edilen filmleri bulma özelliğini geliştir.
- [ ] Ruh hali ve temaya göre film arama özelliğini geliştir.
- [ ] Anlamsal arama sonuçlarını oluştur.
- [ ] Yapay zekâ arama arayüzünü tasarla.
- [ ] Yapay zekâ arama sistemini test et.

## AŞAMA 14 – Dijital yayın platformu entegrasyonu
- [ ] Yayın platformu veri kaynağını sisteme entegre et.
- [ ] Film ve yayın platformu ilişkilerini oluştur.
- [ ] Ülkeye göre platform erişilebilirliğini belirle.
- [ ] Film detayına nereden izlenir bölümünü ekle.
- [ ] Yayın platformuna göre film filtreleme özelliği oluştur.
- [ ] Platform verilerinin güncellenmesini sağla.

## AŞAMA 15 – Yönetici ve ETL kontrol paneli
- [ ] Yönetici paneli arayüzünü oluştur.
- [ ] Veri tabanı kayıt sayılarını göster.
- [ ] ETL süreçlerinin durumunu göster.
- [ ] Manuel veri güncelleme özelliğini oluştur.
- [ ] Otomatik veri güncelleme mekanizmasını geliştir.
- [ ] Son veri güncelleme tarihlerini göster.
- [ ] Hata kayıtları ve işlem loglarını oluştur.
- [ ] Başarısız veri işlemlerini takip et.
- [ ] Kullanıcı yönetimi özelliklerini oluştur.
- [ ] Yönetici panelinin erişim güvenliğini test et.

## AŞAMA 16 – Test, yayınlama ve raporlama
- [ ] Veri doğruluğunu test et.
- [ ] Backend testlerini yap.
- [ ] Frontend testlerini yap.
- [ ] Kullanıcı işlemlerini test et.
- [ ] ETL süreçlerini test et.
- [ ] Öneri ve yapay zekâ sistemlerini test et.
- [ ] Eksik veri ve bağlantı hatalarını yönet.
- [ ] Performans iyileştirmelerini yap.
- [ ] API anahtarlarının güvenliğini kontrol et.
- [ ] Mobil uyumluluğu test et.
- [ ] Projeyi uygun bir ortamda yayınla.
- [ ] GitHub README dosyasını hazırla.
- [ ] Sistem mimarisi diyagramını hazırla.
- [ ] Veri tabanı diyagramlarını hazırla.
- [ ] ETL süreç diyagramını hazırla.
- [ ] Proje raporunu tamamla.
- [ ] Proje sunumunu hazırla.
