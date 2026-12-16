# 4.8 — Film müziklerinin eşleştirilmesi

CineNexus film bestecisini, soundtrack albümünü, albümdeki parçayı ve filmde kullanılmış müziği ayrı ayrı sorgular. Bir kaynakta bağlantı bulunmaması müziğin bulunmadığını göstermez.

```mermaid
erDiagram
    FILM ||--o{ COMPOSER_CREDIT : besteci
    ARTIST ||--o{ COMPOSER_CREDIT : besteler
    FILM ||--o{ SOUNDTRACK : kaynak
    ALBUM ||--o{ SOUNDTRACK : baglanir
    ALBUM ||--o{ RELEASE : baski
    RELEASE ||--o{ TRACK : icerir
    RECORDING ||--o{ TRACK : kayit
    RECORDING }o--o{ ARTIST : icra
    FILM ||--o{ FILM_USAGE : kanit
    RECORDING ||--o{ FILM_USAGE : kullanim
```

## Kaynaklar ve kararlar

- TMDb Original Music Composer kredileri kullanılır. Başka Sound görevlerinden besteci türetilmez. [P86](https://www.wikidata.org/wiki/Property:P86) ayrı besteci kanıtıdır. Ortak QID yoksa kişi adıyla otomatik birleştirme yapılmaz. Bu yüzden kaynak referansı sayısı gerçek kişi sayısından yüksek olabilir.
- Tekil film kimliğinden [P406](https://www.wikidata.org/wiki/Property:P406) ile soundtrack albümüne gidilir. [P436](https://www.wikidata.org/wiki/Property:P436) MusicBrainz Release Group, [P4404](https://www.wikidata.org/wiki/Property:P4404) Recording kimliğidir. [P658](https://www.wikidata.org/wiki/Property:P658) parça listesini ifade eder. Bu alanların tamamı her öğede bulunmaz.
- Release Group albüm ailesidir. Release tek bir yayımdır. Recording ses kaydıdır. Aynı kayıt farklı baskılarda bulunabilir. Disk, konum ve sıra üyelikte saklanır. İsim, besteci ve yıl arama kanıtları aday oluşturur. MusicBrainz Soundtrack sınıfı tek başına filmi belirlemez.
- Eşleşme önceliği doğrulanmış kaynak kimliği, açık MusicBrainz dış bağlantısı, ardından ISRC ile başlık ve sanatçı uyumudur. İki saniyeyi aşan süre farkı ihtiyatlı bir inceleme eşiğidir. Sürüm, sanatçı, yıl, disk ve parça farklılıkları incelenir. Birden fazla aynı öncelikli olasılık belirsiz kalır. Çalma listesi albüm kabul edilmez.
- Albümdeki bir kayıt ancak ayrıca doğrulanmış cue_sheet veya film_credits kanıtı programatik olarak sağlanırsa film kullanımına girer. Bu aşamada böyle bir belge alınmadı. Sıfır kullanım sayısı kanıt kapsamını gösterir.
- Girdideki ayrıntılar source alanlarında bellekte kalır. Film ve kayıt referansları, yöntemler, çelişkiler ve kontrol zamanları ayrı tutulur. API erişimi yoksa diğer kaynakların sonuçları korunur.

## Spotify ve kullanım koşulları

16 Aralık 2026 tarihinde [Developer Terms](https://developer.spotify.com/terms), [Developer Policy](https://developer.spotify.com/policy), [arama](https://developer.spotify.com/documentation/web-api/reference/search), [2026 geçiş kılavuzu](https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide) ve [marka kuralları](https://developer.spotify.com/documentation/design) esas alındı. Uygulama kimliğiyle erişim yalnız denenen arama ve tekil parça detaylarında sınandı. Premium üyelik her uç noktayı açmaz. Arama boyutu 5 ile sınırlıdır.

Katalog nesnesindeki external_urls.spotify önceliklidir. Yalnız geçerli tür ve kimlikten standart HTTPS bağlantısı oluşturulur. Yanlış tür veya kimlik reddedilir. Bağlantı ücretsiz veya bölgesel oynatma garantisi vermez. Gösterimde Spotify kaynağı ve uygun marka işareti belirtilmeli, ilgili içerik Spotify'a geri bağlanmalıdır. Görsel ve metaveri yeniden dağıtımı için izin varsayılmaz. İzin verilen dar geçici önbellek istisnası bu uygulamada kullanılmaz. Kalıcı katalog, ses, söz veya görsel arşivi yoktur. Spotify içeriği yapay zekâ eğitimine, embedding üretimine, öneri modellerine veya kodlama asistanına gönderilmez. Canlı kontrol yalnız toplu sonuçları raporlar. Yayın öncesinde erişim kapsamı ve koşullar tekrar incelenmelidir.

## Kullanım

```powershell
.\venv\Scripts\python.exe -m etl.transform.soundtrack_matching_runner --dry-run
.\venv\Scripts\python.exe -m etl.transform.soundtrack_matching_runner --live --limit 5 --albums 5 --tracks 100 --json --show-links
```

--movie-id yinelenebilir. --show-links yalnız yerel terminalde doğrulanan arama ve detay çiftlerinin kimliklerini ve adreslerini gösterir. --json toplu raporu kaydeder. --dry-run yazmayı engeller. Varsayılan ağ kapalıdır. Çağrı başına en fazla 10 TMDb, 13 Wikidata, 15 MusicBrainz ve token dahil 15 Spotify HTTP denemesi yapılabilir. Daha düşük yapılandırma sınırları geçerlidir. İstemcilerin hız sınırı ve durdurma davranışı korunur. Otomatik HTTP yeniden denemesi kapalıdır. Spotify yetkilendirme yenilemesi aynı bütçededir. 429 ve Retry-After sonrasında yeni bir çalışmayla sınır aşılmamalıdır.

```python
from etl.transform.soundtrack_matching import match_soundtracks, query

g = match_soundtracks(graph, entities, releases=releases, recordings=recordings)
composers = query(g, "composers", movie=157336)
albums = query(g, "soundtracks", movie=157336, status="verified_soundtrack")
members = query(g, "membership", album="Q18552823")
films = query(g, "usage", recording=recording_id)
links = query(g, "links", kind="track")
missing = query(g, "missing", kind="track")
```

## Gerçek film doğrulaması

| TMDb / IMDb | Besteci | Wikidata soundtrack | MusicBrainz Release Group |
|---|---|---|---|
| Interstellar 157336 / tt0816692 | Hans Zimmer | [Q18552823](https://www.wikidata.org/wiki/Q18552823) | [4513c7b9-854e-457f-81d6-3dbeb001beb8](https://musicbrainz.org/release-group/4513c7b9-854e-457f-81d6-3dbeb001beb8) |
| Inception 27205 / tt1375666 | Hans Zimmer | P406 bulunamadı | Başlık adayı |
| Dune 438631 / tt1160419 | Hans Zimmer | [Q108595383](https://www.wikidata.org/wiki/Q108595383) | [6790ad81-5b9c-4362-87c0-6c8e8d3d4100](https://musicbrainz.org/release-group/6790ad81-5b9c-4362-87c0-6c8e8d3d4100) |
| Gladiator 98 / tt0172495 | Hans Zimmer ve Lisa Gerrard | P406 bulunamadı | Başlık adayı |
| The Fellowship of the Ring 120 / tt0120737 | Howard Shore | [Q16252672](https://www.wikidata.org/wiki/Q16252672) | [355b15b8-6074-3e18-8e26-8bd6894a5899](https://musicbrainz.org/release-group/355b15b8-6074-3e18-8e26-8bd6894a5899) |

TMDb altı besteci ilişkisi ve üç kişi verdi. Kişi kimlikleri Hans Zimmer 947, Lisa Gerrard 948 ve Howard Shore 117. Wikidata ayrı kontrolde yedi P86 ilişkisi ve dört QID verdi. [Gladiator](https://www.wikidata.org/wiki/Q128518) için [Djivan Gasparyan](https://www.wikidata.org/wiki/Q471537) ek bir kaynak beyanıdır. İki kümenin sayıları toplanmamalıdır.

## Parça kontrolü

MusicBrainz API ilk istekte APIServerError verdi. Bu nedenle otomatik canlı grafikte Release, Recording ve parça üyeliği sayıları sıfırdır. Aşağıdaki bağlantılar herkese açık MusicBrainz sayfalarında ayrıca kontrol edildi. Baskılar örnektir. Spotify sürümüyle birebir aynı oldukları varsayılmadı.

| Film | MusicBrainz kayıt bağlantısı | İncelenen baskı | Spotify arama ve detay denetimi |
|---|---|---|---|
| Interstellar | [Cornfield Chase](https://musicbrainz.org/recording/442c73a5-8b61-40e6-8eb2-bcd913e1b88d) | [Interstellar](https://musicbrainz.org/release/480c236e-2fee-4d1b-b760-c7c82296ed31) | Sonuç doğrulanamadı |
| Interstellar | [Day One](https://musicbrainz.org/recording/dd7368f1-9a4d-4de0-96c3-dc238a6bccf5) | Aynı baskı | Sonuç doğrulanamadı |
| Inception | [Time](https://musicbrainz.org/recording/e1748d2a-8315-4577-9196-b6a6b96fec3b) | [Inception](https://musicbrainz.org/release/3dc3047a-7b8a-44ab-80b4-0cef96375d72) | Katalog çifti tutarlı |
| Inception | [Dream Is Collapsing](https://musicbrainz.org/recording/41c0b32b-3991-4197-93de-e00d085e1bc7) | Aynı baskı | Katalog çifti tutarlı |
| Dune | [Paul’s Dream](https://musicbrainz.org/recording/0732f7fc-8763-4278-a450-f43e2aac5c98) | [Tekli](https://musicbrainz.org/release/6aab9723-bbcd-43ca-a661-711239901d01) | Katalog çifti tutarlı |
| Gladiator | [Now We Are Free](https://musicbrainz.org/recording/fc2b95ea-7119-4b51-b448-267c22e4a872) | [Gladiator](https://musicbrainz.org/release/d941ac60-525f-4c5f-a0a8-5e1d3891e131) | Birden fazla aday |
| The Fellowship of the Ring | [Concerning Hobbits](https://musicbrainz.org/recording/c5475b37-51fc-45b4-af9d-4f4b867510b3) | [Film müziği](https://musicbrainz.org/release/64dd7483-972d-4391-97ea-97bf835df533) | Katalog çifti tutarlı |

MusicBrainz dış bağlantılarından doğrulanan örnekler [Spotify · Concerning Hobbits](https://open.spotify.com/track/644es5aYPJghtZLjM1rmSP), [Spotify · Inception albümü](https://open.spotify.com/album/2qvA7HmSg1iM6XMiFF76dp) ve [Spotify · Paul’s Dream teklisi](https://open.spotify.com/album/5NPENYJdwcFMwMBlwyfw32). Kimlikler ilgili MusicBrainz sayfalarındaki açık referanslardır. Spotify API çıktıları belgeye kopyalanmadı.

## Ölçümler

Ana koşu 43,25 saniye sürdü. TMDb 5, MusicBrainz 1 ve Spotify token dahil 12 deneme yaptı. Spotify 4 parça ve 3 ayrı albüm için tutarlı katalog bağlantıları döndürdü. Bunlar film kullanımı veya kesin MusicBrainz eşleşmesi sayılmadı. İlk koşuda Wikidata girdi türü hatası sorguyu engelledi. Düzeltme sonrası yalnız Wikidata için 3 isteklik kontrolde 3 albüm kanıtı bulundu. Ön incelemede ayrıca 2 WDQS isteği yapıldı. Veri çerçevelerindeki bağlantıların bellek tahmini ilk koşuda 5.210 bayt, ayrı Wikidata kontrolünde 5.067 bayttı. Tüm süreç belleği ölçülmedi. Interstellar aramasına albüm filtresi eklenmesi dahil son değişiklikler çevrimdışı test edildi. Bütün canlı akış tekrarlanmadı.

32 yeni test ile normal ve ağ engelli tam koşularda 1.289 geçti, 7 entegrasyon testi atlandı. compileall, pip check ve Git denetimi başarılı.
