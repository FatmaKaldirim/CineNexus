# Açık sorunlar ve teknik borç

16 Aralık 2026 · [İlerleme](progress.md) · [Yol haritası](roadmap.md)

Öncelikler çalışma sırası önerisidir. Yüksek ilgili aşamayı veya yayını etkiler, orta doğruluk ve işletim riskini, düşük belge bakımını gösterir.

| Öncelik | Durum | Konu ve kanıt | Hedef aşama | Kapanış ölçütü |
|---|---|---|---|---|
| Yüksek | Kapandı | [MusicBrainz](musicbrainz_integration.md) toplu MBID, çalışma özeti ve kalite kontrolleri tamamlandı | 3.10 | 47 yeni sentetik test vakası ve tam çevrimdışı koşular geçti |
| Orta | İzleniyor | MusicBrainz önce yoğunluk hatası verdi. Önceki iki GET başarılıydı. Canlı doğrulama release arama ve detayla sınırlı | Onaylı canlı doğrulama | Dört varlık türü sentetik testlerde kapsandı. Canlı kapsam ileride ayrıca değerlendirilir |
| Yüksek | Kapsam açık | 3.11 kaynağının adı belgelerde yok. Spotify’ın geçmiş bağlantı testi uygulama entegrasyonunu kanıtlamaz | 3.11 öncesi | Orijinal plan veya kullanıcıyla kapsamı doğrula |
| Orta | Doğrulama bekliyor | [Open Library](open_library_integration.md) çoklu aday düzeltmesi sonrası yalnızca bileşenler tekrar denendi | 3.7 takibi | İzinli ayrı koşuda tam canlı sonucu kaydet |
| Yüksek | Açık | [Google Books](google_books_integration.md) aynı Volume için 722 ve 720 sayfa, başka kayıtta sıfır. Türkçe filtrede farklı diller | 3.12 ve sonrası | Ham değerleri koruyarak kullanıcıyla kalite ve tercih kurallarını test et |
| Yüksek | Açık | Dune için Open Library örneğinde OL893414W, Wikidata P648 alanında OL893415W, OL893461W ve OL893527W var. Pride and Prejudice arama ve eser tarihleri farklı | Eşleştirme aşaması | Eser, baskı ve veri kaynağını ayır. Çelişkiyi belgeleyip doğrula |
| Orta | Sınırlı | [Wikidata](wikidata_integration.md) İngilizce film etiketi eksik. LIMIT sonrasında otomatik devam yok. Niteleyiciler kısmi | 3.9 takibi ve dönüşüm öncesi | Eksik dil ve kesilme işaretlerini incele. Tam kapsam gerekirse sorgu stratejisini değerlendir |
| Orta | İzleniyor | IMDb geçici dizin gereksinimi ve kaynak istemcilerinin süreç bazlı bütçeleri. MusicBrainz hız sınırı süreç içinde, HTTP deneme bütçesi istemci ve çalışma kapsamında uygulanıyor | Pipeline öncesi | Disk kullanımını ölç, tekrar koşularında kalan bütçeyi izle |
| Yüksek | İnceleme bekliyor | IMDb kullanım kapsamı, Google Books saklama ve atıf, Spotify koşulları, MusicBrainz veri sınıfları, görsel hakları ve diğer kaynak lisansları | Kalıcı yükleme, yayın ve yapay zekâ öncesi | [Kaynak koşullarını](data_sources.md) kullanım amacı ve alan bazında yeniden doğrula |
| Orta | Bilinçli boş | OMDB_API_KEY ve JWT_SECRET_KEY tanımlı ancak boş. Mevcut çevrimdışı testleri engellemiyor | İlgili kaynak veya kullanıcı yönetimi öncesi | Yalnız gerekirse güvenli yerel yapılandırma sağla. Değerleri belgeleme |
| Düşük | Tarihsel bilgi | data_sources.md MusicBrainz için beklemede, data_mapping.md IMDb için işleme bekliyor diyor | Belge bakımı | Güncel kanıt için ilerleme ve entegrasyon kayıtlarını kullan |
| Orta | Ertelendi | Temizleme, normalizasyon, birleşim, NumPy, MongoDB ve kullanıcı katmanları | 3.12 ve sonrası | Öğrenme protokolüyle ayrı aşamalarda ele al |

Gerçek servis testlerini sorun listesi nedeniyle kendiliğinden etkinleştirme. Kaynak ve aşama bazında güncel talebi izle.
