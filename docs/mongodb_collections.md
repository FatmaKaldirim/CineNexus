# 5.2 — CineNexus koleksiyon tasarımı

17 Aralık 2026 · [Uygulanan yükleme ve doğrulama](mongodb_load.md) · [Yol haritası](roadmap.md) · [Veri sözlüğü](data_dictionary.md) · [Doğrulama](validation.md)

**Mevcut durum.** Kullanıcı Compass'ta `cinenexus.movies` oluşturdu. 5.1 kontrolünde koleksiyon boştu. Aşağıdaki 18 ad mantıksal tasarımdır. 5.2 sırasında sunucuya yazılmadı. Planlanan 17 ek koleksiyonun hiçbiri bu adımda gerekli değil.

## Bir film sayfası nasıl okunur?

Film listesindeki başlık, tarih, süre, sınırlı tür bilgisi, kaynak bazlı güncel puan ve oy sayısı birlikte okunur. Bunlar `movies` belgesine gömülür. Örneğin bir film puanını göstermek için ayrı puan koleksiyonu gerekmez. İzinli bütçe, gelir ve onların para birimi de filmin özelliğidir. Bilinmeyen değer boş kalır. Aynı başlıklı iki film kaynak kimlikleri farklıysa ayrı kalır.

Oyuncunun biyografisi birden çok filmde kullanılır. Kişiyi `people` içinde bir kez tutup filmdeki görevini `movie_credits` üzerinden bağlamak profil değişikliklerinin her filmde tekrarlanmasını önler. Filmden oyuncuya ve oyuncudan filmografiye aynı bağlantı üzerinden gidilir. Çok sayıda kişi içeren ayrıntı sayfası ek okumalar gerektirir. Film kartında tüm kadroyu veya tüm ülkelerin tekliflerini taşımayız. Bu seçim birlikte okuma ve bağımsız güncellenme durumlarına dayanır. [MongoDB veri modelleme rehberi](https://www.mongodb.com/docs/manual/data-modeling/best-practices/)

## Koleksiyonlar ve kaynakları

Ortadaki sütun dönüşüm sonucundaki anahtarı gösterir. Sağ sütun mantıksal yönü belirtir. Bağlantı birden fazla hedef türü taşıyabiliyorsa her satırın türü hedefi belirler. Fiziksel alanlar ve BSON tipleri bu tabloda tanımlanmaz.

| Koleksiyon | Dönüşüm çıktısı | Bir belgenin anlamı | Referans verdiği koleksiyonlar |
|---|---|---|---|
| movies | 4.5 movies | Birleşik film veya kimliği korunmuş tek kaynaklı film | — |
| people | 4.6 people | IMDb veya TMDb kimliğine sahip kişi profili | — |
| movie_credits | 4.6 relationships | Bir filmde bir kişinin tek rol veya görev kaydı | movies, people |
| books | 4.7 works | Eser, ilk yayımlanma bilgisi ve doğrulanmış eser kimlikleri | — |
| book_editions | 4.7 editions | Bir eserin belirli baskısı, varsa ISBN bu düzeyde | books |
| authors | 4.7 authors | Kaynak kimliğiyle ayrılmış yazar | — |
| book_authorships | 4.7 authorships | Bir eser ve bir yazar arasındaki bağ | books, authors |
| movie_book_relations | 4.7 adaptations | Kanıtlanmış film uyarlamasının kaynak eseri | movies, books |
| soundtracks | 4.8 albums | Film müziği albümü, varsa albüm grubu | — |
| soundtrack_releases | 4.8 releases | Belirli albüm baskısı ve sanatçı referansları | soundtracks, artists |
| artists | 4.8 artists | MusicBrainz sanatçısı veya grubu | — |
| recordings | 4.8 recordings | Baskılar arasında paylaşılabilen ses kaydı | artists |
| tracks | 4.8 membership | Baskıda belirli disk ve sırada yer alan kayıt | soundtrack_releases, recordings, artists |
| movie_soundtrack_relations | 4.8 soundtracks, composers, usage | Filme bağlı albüm, besteci veya kanıtlanmış kayıt kullanımı | movies, soundtracks, people, artists, recordings |
| watch_providers | 4.9 providers | Platform profili | — |
| availability_observations | 4.9 observations | Bir filmin bir bölgedeki zamanlı sorgu sonucu, teklif olmasa bile | movies |
| movie_availability | 4.9 offers | Tek gözleme ait bir platform ve erişim seçeneği | availability_observations, watch_providers |
| etl_logs | 4.10 report | Doğrulama aşamasının çalışma bazında güvenli toplu özeti | — |

## İlişkileri okuma

```mermaid
flowchart LR
    C[movie_credits] --> M[movies]
    C --> P[people]
    B[movie_book_relations] --> M
    B --> W[books]
    E[book_editions] --> W
    H[book_authorships] --> W
    H --> A[authors]
    S[movie_soundtrack_relations] --> M
    S --> L[soundtracks]
    S --> P
    S --> R[recordings]
    S --> I[artists]
    V[soundtrack_releases] --> L
    V --> I
    T[tracks] --> V
    T --> R
    T --> I
    R --> I
    O[availability_observations] --> M
    F[movie_availability] --> O
    F --> D[watch_providers]
```

`etl_logs` bağımsız çalışma özetidir. Oklar kaydın başvurduğu hedefleri gösterir. Örneğin bir film ve iki baskısı olan bir kitap için tek uyarlama bağı yeterlidir.

### Örnek sorgular ve sınır durumları

1. **Aynı kişi hem oyuncu hem yönetmen mi?** Kişi kimliğine bağlı görevleri film bazında grupla. Bir filmde oyuncu ve yönetmen görevleri iki kayıt, filmografide bir film üretir. Kadro sırası ve karakter görev kaydına aittir.
2. **Bir yazarın hangi eserleri uyarlandı?** Yazardan eser-yazar bağlarına, ardından eserlerden uyarlamalara git. İki farklı uyarlama aynı eseri paylaşabilir. Baskı sayısı film sayısını artırmaz. Birden fazla yazar için aynı eser kopyalanmaz.
3. **Albümdeki kayıt gerçekten filmde çalıyor mu?** Albümden baskı ve parça sırası üzerinden kayda git. Kullanım kanıtını ayrıca ara. Film-albüm bağlantısı bütün parçaların filmde duyulduğunu göstermez. Besteci için TMDb kişi bağı veya doğrulanmış sanatçı bağı kullanılabilir. Yalnız Wikidata kimliği varsa kaynak referansı saklama iznine göre korunur. İsim benzerliğiyle kişi, yazar ve müzisyen birleştirilmez.
4. **Türkiye'de abonelikle nerede izlenebilir?** Film için güncel, başarılı, inceleme beklemeyen TR gözlemine bağlı abonelik tekliflerini seç, platform profillerine git. Bir platform aynı anda kiralama ve satın alma sunabilir. Açıkça boş seçenek listeleri (örneğin `rent: []`) başarılı bir teklifsiz gözlem oluşturur ve eski teklifleri geçmişe taşır. Boş bölge nesnesi (`{}`) eksik veridir. Bu durumda son doğrulanmış teklif korunur. Hata da teklif yok anlamına gelmez. Geçmiş gözlemlerin kalıcı saklanması izne bağlıdır.
5. **Aktarıma hazır mı?** Doğrulama özetinde sadece `ready` olumlu sonuçtur. `partial`, `review` ve `blocked` durumları aktarım onayı vermez. Gerçek 4.10 örneği hâlâ `partial`. Bu karar yalnızca teknik uygunluğu gösterir. Saklama izinleri bağımsızdır.

## Ön tasarımdan değişenler

Ön listedeki movie_people, movie_books, movie_soundtracks, providers ve movie_providers için sırasıyla movie_credits, movie_book_relations, movie_soundtrack_relations, watch_providers ve movie_availability adları seçildi. Böylece [sözlük](data_dictionary.md) ile aynı kavram için iki ayrı koleksiyon oluşmuyor. Altı ek koleksiyon eser baskısını, yazarlığı, albüm baskısını, ses kaydını, parça sırasını ve bölge gözlemini ayrı izliyor.

Sözlükteki benzersizlik örnekleri mantıksal başlangıçtır. Yalnız IMDb kaydı için TMDb kimliği olmayabilir. Albüm baskısı kimliği baskıya aittir. Aynı sağlayıcı teklifi farklı gözlemlerde tekrarlanabilir. Tarihçede kimliği yalnız film, ülke, sağlayıcı ve seçenek üzerinden kurmak geçmişi ezer. MongoDB iç kimliği ve kaynak kimliği farklı amaçlara hizmet eder. Fiziksel şema ve indeksler bu aşamada belirlenmedi.

## Kapsam ve veri koruması

- Kayıtların üzerinde izinli kaynak kimliği, gözlem zamanı ve kalite özeti tutulabilir. Film içindeki `sources`, ham `credits`, üçüncü taraf yanıtları ve iç içe grafikler olduğu gibi kopyalanmaz. İnceleme bekleyen adaylar doğrulanmış bağlantılara katılmaz.
- Güncel seri ve yapım şirketi kimliği gibi küçük bilgiler filmle okunabilir. Sınırsız geçmiş, tam video listeleri ve ham anahtar kelime dizileri gömülmez. Bağımsız ekran ihtiyacı belirlenmeyen sözlük grupları için boş koleksiyon açılmaz. Ödüller, üyelik, öneriler ve kullanıcı etkinlikleri mevcut veri akışının dışındadır.
- [Açık sorunlardaki](known_issues.md) kaynak izinleri korunur. Spotify ve Google Books yanıtlarının kalıcı kopyası planlanmadı. IMDb, MusicBrainz ve TMDb/JustWatch dahil izin durumu belirsiz alanlar otomatik saklanamaz. Platform gözlemleri bu açıdan koşullu bir modeldir. Ülke kataloğu ve atıf metni kaynak bağlamı olarak değerlendirilir.
- Toplu çalışma özeti sayaçlar ve durumla sınırlıdır. Gizli değerler, ham hata gövdesi, kişisel veriler ve geçici satır konumları günlüğe alınmaz. Harici sorgu, MongoDB yazımı veya PyMongo bağlantı kodu yoktur.

## Test kanıtı

[Çevrimdışı tasarım testleri](../tests/test_collection_design.py) dönüşüm anahtarlarını ve koleksiyon bağlantılarını, çoklu görevleri, ortak eseri, aynı kaydın iki baskıdaki yerini, boş ve eksik ülke sonuçlarını ve kısmi doğrulama durumunu sınar. Yedi test geçti. İlk denemede eksik ülke bloğu yanlışlıkla teklifsiz gözlem olarak kurgulandı. İki ayrı örnekle düzeltildi. Mevcut dönüşüm kodu değişmedi.

Tam paket ve ağ erişimi engelli tekrarda ayrı ayrı 1.383 test geçti, 7 atlandı. Bu sonuçlar bellek içi ilişki ve tasarım davranışlarını gösterir. Gerçek MongoDB okuma performansı, şema ve yazma davranışları ölçülmedi.
