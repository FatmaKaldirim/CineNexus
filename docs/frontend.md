# CineNexus arayüzü

17 Aralık 2026 · Aşama 7 · [API](backend.md) · [Görseller](frontend_visuals.md) · [Test sonuçları](progress.md)

## Yerelde başlatma

Mevcut kurulumda [ana sayfa](http://127.0.0.1:5173/) ve [API hazır olma kontrolü](http://127.0.0.1:8000/ready) ayrı yerel süreçlerde çalışır. Sunucular kapandığında proje kökünden iki PowerShell terminali açın. Bu aşamada MongoDB hizmeti, Python 3.12 sanal ortamı, Node.js 24.22.3 ve npm 11.19.1 ile doğrulama yapıldı.

**İlk terminalde** yerel MongoDB açıkken FastAPI'yi başlatın.

```powershell
.\venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

**İkinci terminalde** arayüzü çalıştırın. Yeni bir kopyada bağımlılıklar henüz kurulmadıysa önce `frontend` dizininde `npm.cmd ci --ignore-scripts --no-audit --no-fund` çalıştırın.

```powershell
Set-Location frontend
npm.cmd run dev
```

[Uygulamayı açın](http://127.0.0.1:5173/). İki terminal de açık kalır. Elle başlattığınız süreçleri kendi terminallerinde **Ctrl+C** ile durdurabilirsiniz. Vite, API isteklerini 8000 numaralı yerel bağlantı noktasına iletir. Arayüz için ayrı bir API anahtarı veya ortam dosyası gerekmez.

## Üyelik

[Kayıt](http://127.0.0.1:5173/kayit), [giriş](http://127.0.0.1:5173/giris) ve [profil](http://127.0.0.1:5173/profil) ekranları aynı arayüzdedir. Oturum, profil ve çıkış adımları [üyelik kılavuzunda](membership.md) yer alır. Kataloğu üye olmadan da kullanabilirsin.

## Katalogda gezinme

| Sayfa | Denenecek işlem |
|---|---|
| [Ana sayfa](http://127.0.0.1:5173/) | Sağ ve sol ok düğmeleriyle tanıtımı değiştirin. Film başlığının altındaki yönetmen, kitap ve besteci bağlantılarını izleyin. |
| [Keşfet](http://127.0.0.1:5173/filmler) | **Filtreler** bölümünde Peter Jackson'ı seçip **Uygula** düğmesine basın. Yüzük Kardeşliği açıldığında geri dönerek seçimin korunduğunu kontrol edin. |
| [Film detayı](http://127.0.0.1:5173/filmler/438631) | Dune'dan yönetmene, esere, albüme veya besteciye geçin. |
| [Kişiler](http://127.0.0.1:5173/kisiler) | Yönetmen veya oyuncu sekmesini seçin. Bir profilde bağlı filmlere ve görevlere bakın. |
| [Kitaplar](http://127.0.0.1:5173/kitaplar) | Dune'u açın. Frank Herbert'ten esere, eser üzerinden film uyarlamasına dönebilirsiniz. |
| [Film müzikleri](http://127.0.0.1:5173/muzikler) | Albümleri ya da sanatçıları arayın. Varsa baskı ve parça sırası görünür. Bu ekran müzik bilgilerini sunar. |
| [Arama](http://127.0.0.1:5173/arama) | Masaüstünde `/` ile arama kutusuna geçin. `yuzuk` yazıp Enter'a basın. Sonuçları kayıt türüne göre daraltın. Telefonda büyüteç aynı aramayı açar. |

Listeler 12 kayda kadar sayfalanır. Arama, filtre ve sayfa seçimi adres çubuğunda tutulur. Yıl sınırları, IMDb alt puanı, tür, dil, ülke, yönetmen ve oyuncu birlikte kullanılabilir. Sıralama film adına, vizyon yılına, süreye veya iki kaynağın puanlarına göre yapılır. Belirli bir yılı seçmek için iki yıl alanına da aynı değeri girin. Varsayılan sıralama IMDb oy sayısına göre azalandır. Oyuncu veya yönetmen adını yazarak sonuçları daraltın ve eşleşen ilk 100 kişi arasından seçim yapın.

## Kaynak ve sınırlar

- [25.000 filmlik yerel katalog](mongodb_load.md) kişisel kullanım için IMDb ve Wikidata bilgilerini sunar. Oyuncular filmden profile ve profilden filmografiye bağlıdır. Bilinmeyen görseller yerine başlık ve puan gösterilir.
- Dört [temsili görsel](frontend_visuals.md) ve üç kısa tanıtım yazısı arayüzün editoryal içeriğidir. [Görsel eşlemesi](../frontend/src/catalogue.js) TMDb numarasına göre yapılır. API'de film özeti olduğunda o metin kullanılır. Seçki yalnızca API'nin döndürdüğü filmlerden oluşur. Görseli bulunmayan filmler kendi başlıklarıyla gösterilir.
- Kayıt bulunamadığında veya istek başarısız olduğunda okunabilir bir bildirim gösterilir. Ağ hatalarında **Yeniden dene** kullanılabilir. Tarayıcı doğrudan MongoDB'ye veya harici film servislerine bağlanmaz.

## Test ve üretim derlemesi

Aşağıdaki komutlar `frontend` dizininde çalışır. Tarayıcı testleri kurulu Google Chrome'u kullanır. Yerel önizleme sunucusu 4173 numaralı bağlantı noktasında otomatik açılır ve kapanır.

```powershell
npm.cmd test
npm.cmd run build
npm.cmd run test:browser
```

[Node testleri](../frontend/tests/catalogue.test.mjs) sentetik verilerle çalışır. [Varsayılan tarayıcı testleri](../frontend/tests/offline.spec.js) API çağrılarına sentetik yanıt verir. Geçici hata ve tekrar deneme, boş sonuçlar, çoklu karakterler, albüm baskıları, sayfalama ve uzun başlıkları kapsar.

[Gerçek katalog kontrolleri](../frontend/tests/local.spec.js) için FastAPI ve Aşama 5 örnekleri gerekir. Aşağıdaki süreç bayrağı bu koşuda yerel test dosyasını seçer.

```powershell
$env:CINENEXUS_FRONTEND_TEST = "1"
try {
    npm.cmd run test:browser
} finally {
    Remove-Item Env:CINENEXUS_FRONTEND_TEST
}
```

`dist` derleme çıktısı, `node_modules` ve testlerin `.cache` dizini Git kapsamı dışındadır. [Paket kilidi](../frontend/package-lock.json) sürümleri kaydeder.
