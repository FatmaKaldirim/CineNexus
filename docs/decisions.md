# Teknik karar kaydı

16 Aralık 2026 · [Mimari](architecture.md) · [Açık konular](known_issues.md)

Durumlar mevcut kod, entegrasyon belgeleri ve kullanıcı talimatlarına dayanır. Alternatifler karşılaştırma amaçlıdır. Geçmişte her seçeneğin denendiği veya resmen reddedildiği varsayılmaz.

| Konu | Karar ve kanıt | Gerekçe | Alternatif | Avantaj | Sınırlama | Durum |
|---|---|---|---|---|---|---|
| Ortam | etl/config.py ile merkezi Config ve yerel .env | Ayarları koddan ayırma | Modül başına ayar | Ortak doğrulama | Şablon eşitliği izlenmeli | Uygulandı |
| HTTP | Requests ve BaseClient alt sınıfları | Oturum ve hata davranışını paylaşma | Kaynak başına SDK | Az bağımlılık | Kaynağa özgü yanıt kontrolleri gerekli | Uygulandı |
| Erişim | RateLimiter ve sınırlı retry | Kota ve geçici hataları yönetme | Sabit bekleme | Denemeler ölçülebilir | Süreçler arası ortak sayaç yok | Uygulandı, kaynak politikaları farklı |
| IMDb | Yerel sıkıştırılmış TSV, parçalı Pandas işleme | Bellek kullanımını sınırlama | Tam dosyayı belleğe alma | Büyük arşivler işlenebilir | Geçici disk gerekir | [Uygulandı](imdb_integration.md) |
| Kimlikler | Eser, baskı ve Volume ayrı. ISBN yardımcıları ortak | Aynı ISBN birden çok kayıtta görülebilir | ISBN ile erken tekilleştirme | Adaylar korunur | Sonraki eşleştirme gerekir | [Uygulandı](google_books_integration.md) |
| İlişkiler | Sabit SELECT, doğrulanmış QID ve özellikler | Sorgu kapsamını sınırlama | Serbest SPARQL | Öngörülebilir sorgular | Kapsam ve satır sınırı var | [Uygulandı](wikidata_integration.md) |
| Saklama | Google Books canlı yanıtlarını bellekte işleme | Kalıcı kullanım izni belirsiz | Kalıcı önbellek | Arşivleme riski azalır | Yeni çağrılar gerekebilir | [Geçerli](google_books_integration.md) |
| Testler | Sentetik varsayılan koşu, gerçek erişim için marker ve bayrak | Tekrarlanabilirlik ve kota | Her koşuda canlı erişim | Ağsız regresyon | Servis değişimleri ayrı doğrulanmalı | Uygulandı |
| Öğrenme | 3.12 ile kullanıcı uygulamalı dönüşüm yapacak | Pandas ve veri işleme becerileri | Baştan sona otomatik geliştirme | Kullanıcı aktif katılır | Her adımda uygulama zamanı gerekir | [Kullanıcı talimatı](../AGENTS.md) |

Yeni mimari seçimleri kullanıcı onayı olmadan kesinleştirme. Şema, eşleşme algoritması, model ve kimlik doğrulama yöntemi açık konulardır.


## 3.11 — Spotify erişimi

Uygulandı. Kullanıcı verisi gerekmediği için kullanıcı OAuth akışı yerine Client Credentials seçildi. Token bellekte, iki host ayrı ve bütçe ortak. Kişisel kitaplığa erişilemez. Kalıcı katalog kopyası yerine yerel aday kontrolü kullanılır. Bu tercih saklama riskini azaltır ve tekrar sorgu gerektirebilir. [Ayrıntılar](spotify_integration.md)
