# 4.6 — Film, oyuncu ve yönetmen ilişkilerinin oluşturulması

Bir filmde çok sayıda kişi görev alabilir. Aynı kişi farklı filmlerde ve aynı filmde farklı rollerde yer alabilir. Bu yüzden her kişiye tek profil, her kaynak görevine ayrı bağlantı verilir. Modeller bellekte yaşar.

```mermaid
erDiagram
    FILM ||--o{ CREDIT : "görev içerir"
    PERSON ||--o{ CREDIT : "görev alır"
    FILM {
        string movie_id PK
        int tmdb_id
        string imdb_id
        string title
        string release_date
        float imdb_rating
    }
    PERSON {
        string person_id PK
        int tmdb_id
        string imdb_id
        string name
        string known_for_department
    }
    CREDIT {
        string relationship_id PK
        string movie_id FK
        string person_id FK
        string credit_id
        string credit_type
        string role
        string character
        int cast_order
        string job
        string department
    }
```

## Kaynaklar ve seçim kuralları

Film referansı 4.5 ile ortaktır. Film görünümü yıl, tür ve IMDb puanını sonraki analizler için korur. Kişi anahtarı person:tmdb:<id> biçimindedir. İsim eşitliği kimlik kanıtı sayılmaz. IMDb nm kimliği ve harici kimlikler varsa taşınır. Profilde özgün isim, alternatif isimler, doğum, ölüm, doğum yeri, biyografi, görsel, bilinen departman, popülerlik ve kaynak zamanı desteklenir. Önce isteğe bağlı kişi detayı, ardından ilk mevcut kaynak değeri kullanılır. Farklı bilgiler conflicts içinde kalır. Adı olmayan geçerli kimlik reference_only olarak tutulur.

cast oyunculuk sırasını ve karakteri taşır. crew bölümünde yalnız Directing departmanındaki Director yönetmen kabul edilir. Assistant Director, Director of Photography, Original Music Composer ve diğer görevler kendi job alanlarıyla tutulur. credit_type kaynak listesini, role uygulamadaki cast, director veya crew ayrımını gösterir.

İlişkinin anahtarı varsa Credit ID ile oluşturulur. Eksikse film, kişi, liste, karakter, iş ve departman değerlerinden SHA-256 özeti türetilir. Bu durumda aynı görev ve karakterin iki ayrı kaynak olayını ayırma olanağı sınırlıdır. Özdeş tekrar bir kez sayılır. Çelişen aynı anahtarlı ilişkiler incelemeye ayrılır. Geçersiz veya eksik referanslar kabul edilmiş ilişki tablosuna girmez. Kontrol eşitliği okunan görevler = kabul + tekrar + çelişki + geçersiz biçimindedir.

## Kullanım

```python
from etl.transform.relationships import build_relationships, query

graph = build_relationships(movies, details=profiles, chunk_size=50)
cast = query(graph, movie_id=157336, role="cast")
directors = query(graph, movie_id=157336, role="director")
films = query(graph, person_id=525, year=2014)
music = query(graph, job="Original Music Composer")
```

```powershell
.\venv\Scripts\python.exe -m etl.transform.relationships_runner --dry-run
.\venv\Scripts\python.exe -m etl.transform.relationships_runner --live --movie-id 157336 --json
```

Çevrimdışı girdi data/raw/tmdb/movie.json dosyasıdır. --live açıkça seçilir. En fazla 10 film ve programatik people parametresiyle en fazla üç kişi filmografisi istenir. Otomatik retry kapalıdır. --json yalnız toplu ölçümleri saklar. --dry-run yazmayı engeller. Kişi verileri veya medya arşivlenmez.

## Bütünlük ve kapsam

Pandas explode dolu listeleri film kimliği korunarak açar. json_normalize ilişki tablosunu oluşturur. merge many_to_one doğrulaması her iki referansı kontrol eder. groupby farklı görevleri olan kişileri sayar. Parça boyutu geçici girdi belleğini sınırlar. Çıktı kişiler ve ilişkilerle büyür. Raporlanan parça belleği tüm süreç belleğini ölçmez.

Kişi filmografisi sağlanırsa katalog içindeki görevler iki yönden karşılaştırılır. Katalog dışı film referansları external listesinde kalır. Eksik film detayları uydurulmaz. Sorgular yalnız eldeki katalogda, filmografiler yeni tarihten eskiye, oyuncular kaynak sırasına göre döner. Yıl, tür, puan, kişi, rol ve film bağlantıları ileride kariyer ve ortak çalışma analizlerinde kullanılabilir. Bu aşamada kariyer skorları hesaplanmaz.

## 16 Aralık 2026 gerçek veri doğrulaması

Dört film detayı ve iki kişi filmografisi için altı HTTP denemesi başarılı oldu. Dört film de yerel IMDb kimlikleriyle birebir eşleşti. Önceki aşamanın alan denetimi iki doğrulanamayan film alanı bildirdi. Kişi bağlantılarında geçersiz, yinelenen, çelişen veya yetim kayıt bulunmadı.

| Film | TMDb | Oyunculuk | Yönetmenlik | Diğer ekip |
|---|---:|---:|---:|---:|
| Interstellar | 157336 | 37 | 1 | 513 |
| Inception | 27205 | 52 | 1 | 734 |
| Dune (2021) | 438631 | 39 | 1 | 270 |
| The Dark Knight | 155 | 139 | 1 | 149 |
| Toplam | 4 film | 267 | 4 | 1.666 |

1.937 görevden 1.735 benzersiz kişi oluştu. 79 kişi birden fazla görev türü taşıyor. Hiçbir Credit ID eksik değildi. Kişi tarafında yalnız iki yönetmen kontrol edildi. Nolan için 103, Villeneuve için 70 katalog dışı görev referansı vardı. 173 sayısı benzersiz film sayısını ölçmez. Katalog içinde iki taraftan gelen görev kümeleri aynıydı.

| TMDb kişi | Ad | Doğrulanan görevler |
|---:|---|---|
| 525 | Christopher Nolan | Interstellar ve Inception için Director, Writer, Producer. The Dark Knight için Director, Screenplay, Producer, Story |
| 137427 | Denis Villeneuve | Dune için Director, Producer, Screenplay |
| 10297 | Matthew McConaughey | Interstellar, Cooper |
| 6193 | Leonardo DiCaprio | Inception, Dom Cobb |
| 3894 | Christian Bale | The Dark Knight, Bruce Wayne |
| 947 | Hans Zimmer | Dört filmde Original Music Composer. Ayrıca Dune için Music Producer, Interstellar için Music Supervisor |

İlişki oluşturma 0,035 saniye, en büyük geçici parça 505.386 bayt, IMDb taraması ve canlı isteklerle toplam 30,99 saniye. 30 yeni testle normal ve ağ engelli tam koşularda ayrı ayrı 1.239 geçti, 7 atlandı. compileall, pip check ve Git boşluk denetimi başarılı.
