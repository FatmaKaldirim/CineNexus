# CineNexus çalışma kuralları

CineNexus, film, kişi, kitap ve müzik verilerini izlenebilir biçimde toplayarak sinema keşfi, analitik ve öneriler sunmayı amaçlar. Güncel kapsamı ilerleme kaydından belirle.

## Her yeni oturumda zorunlu başlangıç

1. Geliştirmeden önce bu AGENTS.md dosyasını oku.
2. [Yol haritasını](docs/roadmap.md) oku.
3. [İlerleme kaydını](docs/progress.md) ve [güncel görevi](docs/current_task.md) oku. Kullanıcının açıkça onayladığı kapsamı doğrula.
4. [Mimariyi](docs/architecture.md), [kararları](docs/decisions.md) ve ilgili kaynak belgesini incele.
5. [Açık sorunları](docs/known_issues.md) kontrol et.
6. Etkin aşamayı, bağımlılıklarını ve kullanıcının ne istediğini belirle. Belgeler çelişirse güncel kodu ve test kanıtını karşılaştır, belirsizliği bildir.
7. git status --short ile mevcut çalışmayı belirle. İlgili dosyaları, gerçek imzaları ve testleri oku. Kullanıcı değişikliklerini koru.
8. Yalnızca istenen aşamada çalış. Bitmiş işleri yeniden yapma. Sırayı koru, kullanıcı onayı olmadan sonraki aşamaya geçme.

## Adım adım geliştirme ve onay

Yalnızca docs/current_task.md içinde belirtilen ve kullanıcı tarafından açıkça onaylanan görevleri gerçekleştir. Dosyada yer almak, yol haritasında sırada olmak veya bir kutunun işaretlenmesi tek başına onay sayılmaz. Kısmi onay yalnızca belirtilen işleri kapsar. Görev kaydı ya da onay eksikse veya kapsamlar çelişiyorsa uygulamaya başlamadan önce kullanıcıdan açıklama iste.

3.12 sonrasındaki aşamalarda kullanıcı açıkça onaylamadan yeni görev talimatı oluşturma veya mevcut talimatları değiştirme. Bu kural tüm proje belgelerinde geçerlidir. Görev talimatını düzenleme onayı, görevi uygulama izni vermez. Tamamlanma kaydı tutarken talimatları değiştirme.

1. Her oturumda yalnızca kullanıcının açıkça onayladığı aşamada çalış. Yol haritasındaki aşama numaralarını, alt görevleri ve sırayı koru. Aşamaları birleştirme, atlama veya yeniden sıralama.
2. Aşamaya başlamadan önce alt görevleri yol haritasındaki sırayla kullanıcıya kontrol listesi olarak sun. Tamamlananları `[x]`, kalanları `[ ]` ile göster.
3. Alt görevleri sırayla gerçekleştir. Her görev tamamlandığında kutusunu işaretle ve ilerleme kaydını güncelle.
4. Aşamanın tüm alt görevleri bitmeden ve gerekli testleri başarıyla tamamlanmadan aşama kutusunu işaretleme. Eksik, atlanan veya başarısız testleri raporla.
5. Aşama sonunda Türkçe sonuç raporunu sun ve dur. Sonraki aşamaya geçmek için kullanıcının açık onayını bekle.
6. 3.12 dahil tüm sonraki aşamalarda uygulamalı öğretici mod zorunludur. Listeyi sunduktan sonra yalnızca sıradaki alt görevi açıkla. Kullanıcının uygulayıp tamamlamasını bekle. Sonucu birlikte kontrol ettikten sonra görevi işaretle ve sıradaki alt göreve geç.

## Öğrenme anlaşması

3.11 dahil veri kaynağı entegrasyonlarını kullanıcı talebiyle Codex uygulayabilir. 3.12 itibarıyla Pandas ile temizleme, normalizasyon, eşleştirme ve birleştirmeyi kullanıcı uygulayarak öğrenecek. NumPy, MongoDB, PyMongo ve MongoDB Compass çalışmalarında da kullanıcı aktif katılır. Küçük adımlar halinde amacı ve kodu açıkla, kullanıcıya deneme fırsatı ver, sonucunu birlikte incele. Açıkça istemedikçe tüm kodu yazıp işi onun yerine bitirme.

## Proje düzeni

- Windows PowerShell ve mevcut venv içindeki Python 3.12 kullanılır. Requests, python-dotenv, Pandas, NumPy ve Pytest mevcut araçlardır. Hedef uygulama katmanları MongoDB/PyMongo, FastAPI ve React/Node.js kullanacak. Kurulu paket çalışır özellik kanıtı değildir. Gereksiz bağımlılık ekleme.
- etl/config.py merkezi ayarlardır. etl/clients HTTP, etl/extract kaynak toplama, etl/utils ortak yardımcılar içindir. etl/transform, etl/load ve etl/pipeline.py ileriki aşamalara ayrılmıştır. backend ve frontend uygulama katmanlarıdır. data/raw ve data/processed veri, logs günlük, tests otomatik test, docs Türkçe teknik belge dizinleridir.
- PEP 8, açıklayıcı docstring ve tür ipuçları kullan. Modül, fonksiyon ve değişken adları snake_case, sınıflar PascalCase, sabitler ve ortam ayarları UPPER_SNAKE_CASE olsun. Mevcut kaynak_adı_client.py, kaynak_adı_extractor.py ve test_*.py örüntülerini izle. Değişebilir varsayılan argüman kullanma.
- İçe aktarmada ağ, yazma veya veritabanı işlemi yapma. BaseClient, Config ve mevcut yardımcıları yeniden kullan. Endpoint ve parametreleri resmi belgelerle doğrula. TLS ve hedef kontrollerini koru. Dışarıdan verilen istemcinin sahipliğini devralma.
- Extract içinde kaynak alanlarını ve kimlikleri koru. UTC, kaynak, durum, kalite ve hata bilgisini izle. Eksik veriyi uydurma. Kaynaklar arası dönüşümü ayrı tut. Saklama izinlerini denetle, izinli yazımlarda güvenli dosya yardımcılarını kullan.
- Merkezi exception, retry, RateLimiter ve logger kullan. Geçici hatalarda kaynak politikasına göre sınırlı bekleme, jitter ve Retry-After uygula. Her HTTP denemesini bütçeye say. Kalıcı hatayı tekrarlama. Kısmi sonucu sakla.
- Gizli değerleri, kimlik doğrulama başlıklarını, tam sorgu URL’lerini ve ham hata gövdelerini ekrana, loglara, belgelere veya fixture’lara koyma. .env yereldir. .env.example gizli değer içermez. Değişken adlarını iki dosyada eş tut.
- .gitignore korumalarını sürdür. Ortam sırlarını, venv, cache, logs, ham ve işlenmiş verileri Git’e ekleme. Onaysız commit, push veya geçmiş değişikliği yapma.

## Aşama sonu

1. Sentetik, deterministik ve ağsız test yaz. Önce ilgili testleri, ardından proje kökünden aşağıdaki kontrolleri çalıştır. Önceki davranışları koru. Testleri geçmek için korumaları gevşetme.

```powershell
.\venv\Scripts\python.exe -m pytest tests -q -rs
.\venv\Scripts\python.exe -m compileall etl tests
.\venv\Scripts\python.exe -m pip check
git diff --check
git status --short
```

2. Entegrasyonları varsayılan olarak kapalı tut. Yalnızca istenen entegrasyonu ilgili marker ve geçici süreç bayrağıyla çalıştır. Denemeleri süreçler boyunca takip et. Atlanan testi geçmiş sayma.
3. Git kapsamını, sır sızıntısını ve ortam şablonunu kontrol et. Yeni dosyaları ayrıca incele.
4. Her aşamada docs/progress.md ve docs/roadmap.md güncelle. Tarih, kanıt, dosyalar, açık işler ve sonraki adımı yaz. Gerektikçe mimari, karar, sorun ve entegrasyon belgelerini eşitle.
5. Türkçe sonuç raporu ver. Kullanıcının onayını bekle.

