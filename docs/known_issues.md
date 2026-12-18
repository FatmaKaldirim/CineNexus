# Açık sorunlar ve teknik borç

17 Aralık 2026 · [İlerleme](progress.md) · [Yol haritası](roadmap.md)

Öncelikler çalışma sırası önerisidir. Yüksek ilgili aşamayı veya yayını etkiler, orta doğruluk ve işletim riskini, düşük belge bakımını gösterir.

| Öncelik | Durum | Konu ve kanıt | Hedef aşama | Kapanış ölçütü |
|---|---|---|---|---|
| Yüksek | Kapandı | [MusicBrainz](musicbrainz_integration.md) toplu MBID, çalışma özeti ve kalite kontrolleri tamamlandı | 3.10 | 47 yeni sentetik test vakası ve tam çevrimdışı koşular geçti |
| Orta | İzleniyor | MusicBrainz önce yoğunluk hatası verdi. Önceki iki GET başarılıydı. Canlı doğrulama release arama ve detayla sınırlı | Onaylı canlı doğrulama | Dört varlık türü sentetik testlerde kapsandı. Canlı kapsam ileride ayrıca değerlendirilir |
| Orta | İzleniyor | 3.11 Spotify kapsamı doğrulandı. Dashboard katmanı, tekil albüm ve sanatçı erişimi canlı doğrulanmadı | Yayın öncesi | Gerekli erişim ve güncel kullanım haklarını kontrol et |
| Orta | Doğrulama bekliyor | [Open Library](open_library_integration.md) çoklu aday düzeltmesi sonrası yalnızca bileşenler tekrar denendi | 3.7 takibi | İzinli ayrı koşuda tam canlı sonucu kaydet |
| Yüksek | Açık | [Google Books](google_books_integration.md) aynı Volume için 722 ve 720 sayfa, başka kayıtta sıfır. Türkçe filtrede farklı diller | 4 ve sonrası | Ham değerleri koruyarak kullanıcıyla kalite ve tercih kurallarını test et |
| Yüksek | Açık | Dune için Open Library örneğinde OL893414W, Wikidata P648 alanında OL893415W, OL893461W ve OL893527W var. Pride and Prejudice arama ve eser tarihleri farklı | Eşleştirme aşaması | Eser, baskı ve veri kaynağını ayır. Çelişkiyi belgeleyip doğrula |
| Orta | Sınırlı | [Wikidata](wikidata_integration.md) İngilizce film etiketi eksik. LIMIT sonrasında otomatik devam yok. Niteleyiciler kısmi | 3.9 takibi ve dönüşüm öncesi | Eksik dil ve kesilme işaretlerini incele. Tam kapsam gerekirse sorgu stratejisini değerlendir |
| Orta | İzleniyor | IMDb geçici dizin gereksinimi ve kaynak istemcilerinin süreç bazlı bütçeleri. MusicBrainz hız sınırı süreç içinde, HTTP deneme bütçesi istemci ve çalışma kapsamında uygulanıyor | Pipeline öncesi | Disk kullanımını ölç, tekrar koşularında kalan bütçeyi izle |
| Yüksek | İnceleme bekliyor | IMDb kullanım kapsamı, Google Books saklama ve atıf, Spotify koşulları, MusicBrainz veri sınıfları, görsel hakları ve diğer kaynak lisansları | Kalıcı yükleme, yayın ve yapay zekâ öncesi | [Kaynak koşullarını](data_sources.md) kullanım amacı ve alan bazında yeniden doğrula |
| Orta | Bilinçli boş | OMDB_API_KEY ve JWT_SECRET_KEY tanımlı ancak boş. Mevcut çevrimdışı testleri engellemiyor | İlgili kaynak veya kullanıcı yönetimi öncesi | Yalnız gerekirse güvenli yerel yapılandırma sağla. Değerleri belgeleme |
| Düşük | Tarihsel bilgi | data_sources.md MusicBrainz için beklemede, data_mapping.md IMDb için işleme bekliyor diyor | Belge bakımı | Güncel kanıt için ilerleme ve entegrasyon kayıtlarını kullan |
| Orta | Kısmi | Yerel aktarım sınırlı profilde doğrulandı. Geniş katalog ve kullanıcı katmanları açık | 5 ve sonrası | [İlerleme](progress.md) |

Gerçek servis testlerini sorun listesi nedeniyle kendiliğinden etkinleştirme. Kaynak ve aşama bazında güncel talebi izle.

## 4.1 takibi

- Orta · Açık · MusicBrainz iki APIServerError verdi. Gelecek onaylı örneklemede hizmet erişimini ve gerçek veri profilini doğrula.
- Yüksek · Aşama 3 takibi · Film yorumları ve ham arşiv kapsamı henüz doğrulanmadı. Kaynak lisanslarını kontrol etmeden arşiv açma.
- Orta · Sonraki kalite incelemesi · İlk 1.000 kayıt ve tekil canlı örnekler tüm kaynağı temsil etmez. Alanın yokluğunu, boş metni ve uygulanamayan alanları ayrı değerlendir.

## 4.2 — 16 Aralık 2026

MusicBrainz baskısı ve 62 parça doğrulandı. Ayrı recording isteği APIServerError ile sonuçlandı. Tam katalog doğrulanmadı. Ayrı uçlarda gelen veya uygulanamayan alanlar eksik sayısını artırabilir. Örneklem oranları tüm kaynağa genellenemez. [Ayrıntılar](missing_data_management.md)

## 4.3 — Tekrarlanan kayıtların temizlenmesi

MusicBrainz canlı sorgusu başarısız. Parça indeksinin kapsamı kategori başına 10.000 satır. [Rapor](deduplication.md)

## 4.4 — Tarih ve sayısal veri formatlarının standartlaştırılması

İki TMDb homepage ve Google Books önizleme ile görsel bağlantıları doğrulanamadı. MusicBrainz canlı erişimi sunucu hatasıyla sınırlı kaldı. Dil, para birimi ve bağlantı listeleri sınırlıdır. [Rapor](data_normalization.md)

## 4.5 — TMDb ve IMDb kayıtlarının ortak ID üzerinden eşleştirilmesi

İki homepage doğrulanamadı. Başlık ve tür farklılıkları korunuyor. Interstellar ilk isteğin ardından tek ek denemede doğrulandı. [Rapor](movie_matching.md)

## 4.6 — Film, oyuncu ve yönetmen ilişkilerinin oluşturulması

İki kişi filmografisi doğrulandı. 173 katalog dışı görev referansı ayrı tutuldu. Film alanları için iki doğrulama bulgusu açık. Tüm filmografiler doğrulanmadı. [Rapor](movie_person_relationships.md)

## 4.7 — Kitap uyarlamalarının eşleştirilmesi

Dune Work kimliği ve baskı başlığı, Pride and Prejudice ilk yayın yılı ile dört çoklu Work bağlantısı incelemede. [Rapor](book_adaptation_matching.md)

## 4.8 — Film müziklerinin eşleştirilmesi

MusicBrainz API sunucu hatası verdi. 2 filmde P406 saptanmadı. Spotify için 3 aday kesinleşmedi. Gladiator besteci listeleri farklı. Wikidata düzeltmesi ayrı canlı kontrolde doğrulandı. [Rapor](soundtrack_matching.md)

## 4.9 · 17 Aralık 2026

GG kodu 10 filmde desteklenen bölge diziniyle çelişti. Bir geçersiz bölge girdisi sayıldı. Yayın öncesinde TMDb ve JustWatch atıfları, saklama ve yeniden dağıtım izinleri doğrulanmalı. [Doğrulama](provider_matching.md)

## 4.10 · 17 Aralık 2026

Yerel IMDb örneğindeki 10 film temizdi. Gerçek kişi, kitap, müzik ve platform grafikleriyle birlikte aktarım uygunluğu doğrulanmadı. Sonuç partial. [Kontroller](validation.md)

## 5 — Katalog · 18 Aralık 2026

[Yerel yükleme](mongodb_load.md) üç film sınırını ve zorunlu kitap ve albüm koşulunu kaldırdı. Kaynakların her birinde ayrı kullanım sınırları geçerlidir. IMDb içeriği kişisel, ticari olmayan yerel kullanım içindir. Yayımlama ve paylaşma bu çalışmanın kapsamı dışındadır.

- 25.000 filmden 686'sında doğrulanmış başrol oyuncusu ve birinde yönetmen kaydı bulunmadı. IMDb Principals tam kadro sağlamaz. 6.806 tekrarlanan görev satırı birleştirildi, bir kişi adı çözülemedi. 18 filmin süresi ve 15 filmin türü eksik. Vizyon yılı, puan ve oy sayısı tüm seçili filmlerde var.
- Kaynak çakışması olan 40 IMDb kimliği için yeni Wikidata bağlantısı kurulmadı. Uyarlamalar İngilizce etiketi bulunan edebî eserlerle sınırlıdır. Haricî eser, baskı, ses kaydı veya platform bağlantısı uydurulmadı. Eser baskıları, albüm baskıları, parçalar, kayıtlar ve üç platform koleksiyonu bu yüklemede boş kaldı.
- İlk arşivlerle yeni indirilen dosyaların tarihleri farklı. Yeniden çalıştırma otomatik silme yapmaz. Tek düğümde kesinti sırasında bir partinin bir kısmı yazılabilir. Başarılı partilerden sonraki devam ve tam tekrar denendi.
- İlk tam denetimde 30 saniyelik soket süresi aşıldı. Kimlik kümeleriyle çalışan denetim 549.744 referansı doğruladı. Bellek ihtiyacı hedef kimlik sayısıyla artar.

## 6 — Katalog API'si · 18 Aralık 2026

Oyuncu ve yönetmen listeleri, film ve kişi detayı, arama, filtreler ve analizler yerel katalogla denendi. Büyük listelerde kesin toplamlar için maliyet sürüyor. 102.521 oyuncunun ilk sayfası yerel ölçümde 3,39 saniye, bir oyuncunun adla aranması 0,54 saniye sürdü. Her ilişki grubu detayda en fazla 100 kayıt gösterir. Fazlası varsa truncated işaretlenir.

## 7 — Katalog arayüzü · 18 Aralık 2026

Kişi filtreleri adla daraltılabilir. Filmlerin büyük bölümünde Türkçe ad, dil, ülke, TMDb puanı veya görsel yok. IMDb puanı ve oy sayısı kullanılır. Albümler katalog kaydıdır, ses oynatma yoktur.

Chrome testleri 320–1.440 piksel genişliklerini kapsar. Fiziksel telefon veya başka tarayıcı motorlarında doğrulama yapılmadı. Dört temsili yerel görsel ve üç kısa tanıtım yazısı mevcut örneklerle sınırlı. Yeni filmler kendi başlıklarıyla gösterilir. Yerel geliştirme ve önizleme doğrulandı. Dış yayına geçilmedi.

## 8 · 17 Aralık 2026

[Üyelik sistemi](membership.md) tek süreçli yerel geliştirme ortamında doğrulandı. HTTP üzerinden yerel çerez kullanılır. Dış yayın için HTTPS, sunucular arası imza anahtarı yönetimi ve ortak hız kontrolü ayrıca ele alınmalıdır. Kayıt ve giriş deneme sınırı süreçteki tüm kullanıcıları birlikte kapsar. E-posta biçimi denetlenir. E-posta doğrulama iletisi, parola sıfırlama, kullanıcı adı ve e-posta değişikliği bu kapsamda yoktur.

Gerçek tarayıcı testi standart geçici üye ile çalıştı. Yöneticiye izin veren akış sentetik hesaplarla sınandı. Kalıcı yönetici oluşturulmadı. Profilde dil ve bölge tercihleri saklanır, arayüz dili değişmez. Yeni kullanıcı oluşturmak için katalog verisi gerekmez.
