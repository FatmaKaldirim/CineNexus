# Teknik karar kaydı

17 Aralık 2026 · [Mimari](architecture.md) · [Açık konular](known_issues.md)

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
| Öğrenme | Uygulamalı eğitim ertelendi | Zaman planı | Kullanıcı uygulaması | Codex onaylanan aşamayı yürütür | Eğitim için belgeler korunur | Kullanıcı kararı |

Yeni mimari seçimleri kullanıcı onayı olmadan kesinleştirme. Şema, eşleşme algoritması, model ve kimlik doğrulama yöntemi açık konulardır.


## 3.11 — Spotify erişimi

Uygulandı. Kullanıcı verisi gerekmediği için kullanıcı OAuth akışı yerine Client Credentials seçildi. Token bellekte, iki host ayrı ve bütçe ortak. Kişisel kitaplığa erişilemez. Kalıcı katalog kopyası yerine yerel aday kontrolü kullanılır. Bu tercih saklama riskini azaltır ve tekrar sorgu gerektirebilir. [Ayrıntılar](spotify_integration.md)

## 4.2 — 16 Aralık 2026

Eksiklik nedeni ve Pandas null sayısı ayrı izlenir. Zorunlu alan sorunu inceleme gerektirir. Bilinmeyen değerler doldurulmaz, sıfırlar korunur ve ham kayıtlar değiştirilmez. [Ayrıntılar](missing_data_management.md)

## 4.3 — Tekrarlanan kayıtların temizlenmesi

Aynı anahtar ve içerikte ilk kayıt tutulur, çelişkide bütün grup korunur. [Rapor](deduplication.md)

## 4.4 — Tarih ve sayısal veri formatlarının standartlaştırılması

Kısmi takvim tarihleri metin ve hassasiyetle korunur. Saat dilimi olmayan işlem zamanları incelemeye gider. Para Decimal olarak tutulur. [Rapor](data_normalization.md)

## 4.5 — TMDb ve IMDb kayıtlarının ortak ID üzerinden eşleştirilmesi

TMDb merkezli kaynak anahtarları kararlı referans sağlar. Tekil ve doğrulanmış IMDb bağlantıları birleştirilir. [Rapor](movie_matching.md)

## 4.6 — Film, oyuncu ve yönetmen ilişkilerinin oluşturulması

Credit ID önceliklidir. Yoksa film, kişi, görev ve karakter bileşimi kullanılır. Yönetmen için Directing ve Director birlikte aranır. [Rapor](movie_person_relationships.md)

## 4.7 — Kitap uyarlamalarının eşleştirilmesi

P144 ancak edebi kaynak kanıtıyla uyarlama sayılır. ISBN baskı kanıtıdır. [Rapor](book_adaptation_matching.md)

## 4.8 — Film müziklerinin eşleştirilmesi

Besteci, icracı ve filmde kullanım kanıtları ayrıdır. Spotify API çıktıları bellekte tutulur. Kalıcı raporlara toplu sayaçlar yazılır. [Rapor](soundtrack_matching.md)

## 4.9 · 17 Aralık 2026

Türkiye varsayılan bölgedir. TMDb / JustWatch teklifleri gözlem anıyla sınırlıdır. Kalıcı çıktı yalnız toplu ölçümleri içerir. Fiyat ve dil çıkarımı yapılmaz. [Doğrulama](provider_matching.md)

## 4.10 · 17 Aralık 2026

Kritik hata ve kayıt hatası aktarımı engeller. Eksik kapsam partial, tam kapsamdaki uyarı review üretir. Yalnız ready uygun kabul edilir. Aykırı değerler silinmez. [Kontroller](validation.md)

## 5.2 · 17 Aralık 2026

Film kartında birlikte okunan güncel ve sınırlı değerler gömülür. Paylaşılan profiller, birden çok görev, eser ve baskılar, kayıtların albümdeki yerleri ile ülke gözlemleri referanslarla ayrılır. Film kartı az sayıda okuma gerektirir. Ayrıntılar için ek sorgular gerekir. [Koleksiyon tasarımı](mongodb_collections.md)

## 5.3 · 17 Aralık 2026

Dahili referanslar ObjectId, kaynak kimlikleri kendi tipleriyle tutulur. En az bir TMDb veya IMDb film kimliği gerekir. Bilinmeyen isteğe bağlı alanlar atlanır. Sınırlı listeler, kapalı nesneler, koşullu müzik hedefleri ve erişim gözlemleri tanımlandı. Bu kurallar belge dışı bütünlük ve izin kontrollerinden bağımsızdır. [18 koleksiyonun şeması](mongodb_schema.md)

## 5.4–5.8 · 17 Aralık 2026

Yerel hedefle sınırlı, varsayılan olarak yazmayan komut satırı akışı seçildi. Kimlik eşleştirmesi ve TR erişim gözlemleri geçici olarak işlenir. 18 Aralık 2026 güncellemesiyle canlı profil Wikidata alanlarıyla sınırlı kalırken, kişisel yerel toplu profil resmî IMDb veri dosyalarını da kullanır. Kitap uyarlaması ve albüm isteğe bağlıdır. Bağlantı varsa kanıt gerekir. Kişiler IMDb veya TMDb kimliğiyle kabul edilir. Tek sunucuda tüm işlem için işlem bütünlüğü varsayılmaz. Benzersiz anahtarlar, sürüm denetimi ve tekrar çalıştırma kullanılır. [Gerekçe ve sınırlar](mongodb_load.md)

## 6 · 17 Aralık 2026

Yerel [FastAPI kataloğu](backend.md) yalnızca okuma işlemleri sunar. Aşama 5'in bağlantı ve hedef kontrolleri korunur. Uygulama başına tek MongoClient kullanılır. Kaynaklara yeni HTTP isteği gönderilmez. Dışarıya sunulacak alanlar yanıt modelinde açıkça seçilir. MongoDB kimlikleri JSON içinde metin olarak taşınır. İzleme ve yükleme alanları dışarıya verilmez.

[Liste parametreleri](https://fastapi.tiangolo.com/tutorial/query-param-models/) veri erişiminden önce doğrulanır. Sorgu değeri MongoDB operatörü olarak yorumlanmaz. Aramada Türkçe harfler ile ASCII yazımları eşleştirilir. Sayfa ve toplam aynı toplulaştırmada hesaplanır. Sıralamada son anahtar belge kimliğidir. Rol listeleri kişiler üzerinden tekilleştirilir. Detaylarda ayrı karakterler korunur. Eksik puanlar ortalama dışında kalır.

## 7 · 17 Aralık 2026

[React Router](https://reactrouter.com/start/declarative/installation) ile tarayıcı geçmişine yazılan sayfalar ve [Tailwind CSS'in Vite eklentisi](https://tailwindcss.com/docs/installation/using-vite) kullanıldı. [Vite yönlendirmesi](https://vite.dev/config/server-options.html#server-proxy) API isteklerini yerelde tutar. FastAPI'nin erişim ayarları değişmedi. Kullanıcı girişleri sorgu parametreleri olarak kodlanır. Tarayıcıya ortam sırrı verilmez.

Arayüz koyu zeminde turuncu vurgu ve yerel Manrope yazı tipi kullanır. Tanıtım geçişi kullanıcı denetimindedir. [Özgün görseller ve tanıtım yazıları](frontend_visuals.md) ilgili TMDb numarası için yalnızca arayüzde kullanılır. API kaydı yoksa film kartı üretilmez. Kitap ve müzik simgeleri ile plak çizimi CSS ve Lucide bileşenlerinden oluşur.

## 8 · 17 Aralık 2026

[Üyelik kuralları](membership.md) veri sözlüğündeki hesap alanlarına dayanır. Kullanıcı adı ve e-posta normalleştirilir. Benzersizlik MongoDB indeksleriyle korunur. Parolalar [Argon2id](../backend/accounts/passwords.py) ile işlenir. Biçim denetimi için email-validator eklendi. E-posta sunucularına sorgu gönderilmez.

[İmzalı oturum](../backend/accounts/tokens.py) kişisel bilgi ya da rol içermez. Hesap kimliği ve oturum özeti birlikte doğrulanır. Süre dolumu, çıkış, pasif hesap ve rol değişiklikleri doğrudan sunucuda denetlenir. API üzerinden yetki verme yolu bulunmaz. Üyelik işlemlerinde katalog istemcisinden ayrı, yalnızca aynı kökene çerez gönderen bir istemci kullanılır. Yerel kurulumda yeni bir kalıcı imza anahtarı üretildi. Ortam şablonundaki gizli alan boş kaldı.
