# CineNexus üyelik kılavuzu

17 Aralık 2026 · Aşama 8 · [Arayüz](frontend.md) · [Katalog API](backend.md) · [Test sonuçları](progress.md)

## Kendi hesabını oluşturma

1. [Kayıt ekranını](http://127.0.0.1:5173/kayit) aç. Yerel servisler kapalıysa [başlatma komutlarını](frontend.md) kullan. Aynı portta ikinci bir sunucu başlatma.
2. Kullanıcı adını 3–30 karakterle yaz. Türkçe ve İngilizce harfler, rakamlar ve alt çizgi kullanılabilir. İlk karakter harf veya rakam olmalı. E-posta biçimi kontrol edilir. Doğrulama iletisi gönderilmez.
3. 15–128 karakterlik bir parola belirle. Parola alanı boşlukları korur. **Hesap oluştur** düğmesine bas.
4. [Giriş ekranında](http://127.0.0.1:5173/giris) kullanıcı adını veya e-posta adresini ve parolanı gir. Kullanıcı adı ve e-posta adresi küçük harfe dönüştürülür.
5. [Profilim](http://127.0.0.1:5173/profil) sayfasında **Düzenle** ile görünen adı, biyografiyi, iki harfli dil ve bölge kodlarını değiştirebilirsin. **Kaydet** değişiklikleri işler. **Vazgeç** düzenlemeyi geri alır. Dil tercihi profil bilgisidir. Arayüz Türkçe kalır.
6. **Çıkış yap** bu tarayıcının oturumunu iptal eder. Aynı kökendeki diğer açık sekmeler de oturum durumunu yeniler. Başka cihazların kendi oturumları etkilenmez.

Telefonda üyelik bağlantısı üst çubuktaki kişi simgesidir. Girişten sonra kullanıcı adının ilk harfi görünür. Kullanıcı adı ve e-posta değişikliği, parola sıfırlama ve doğrulama e-postası bu kapsama dahil değildir.

## Roller

| İşlem | Ziyaretçi | Kullanıcı veya moderatör | Yönetici |
|---|---|---|---|
| Kataloğu okuma | Evet | Evet | Evet |
| Kendi profilini okuma ve düzenleme | Hayır | Evet | Evet |
| Toplam ve etkin hesap sayılarını görme | Hayır | Hayır | Evet |
| API üzerinden başka bir hesabın profilini değiştirme veya rol atama | Hayır | Hayır | Hayır |

Yeni hesaplara her zaman `user` rolü verilir. İlk hesap da bu kurala tabidir. Üye özetinde yalnızca iki sayı bulunur. Profildeki rol sunucudan alınır. Yönetici rolü verme işlemi kayıt ve profil isteklerine kapalıdır. Bu aşamada kalıcı yönetici veya örnek hesap oluşturulmadı.

## API ve veri yapısı

[Üyelik API şeması](http://127.0.0.1:8000/api/v1/auth/docs) ayrı sunulur. Aşağıdaki yolların önüne `/api/v1/auth` gelir. Çerezleri tarayıcı yönetir. Uygulamadaki [üyelik istemcisi](../frontend/src/account/client.js) değişiklik yapan istekleri aynı kökenden JSON biçiminde gönderir. Katalog sorguları kimlik bilgisi gerektirmez.

| Yöntem ve yol | Sonuç |
|---|---|
| `POST /register` | 201, standart hesap ve sahip profili. İsim veya adres çakışmasında 409 |
| `POST /login` | 200, sahip profili ve oturum bitişi. Geçersiz bilgide 401 |
| `GET /session` | 200, oturum veya oturum yoksa null |
| `GET /me` | 200, yalnızca oturum sahibinin profili |
| `PATCH /me` | 200, değiştirilen alanlar işlendikten sonraki profil |
| `GET /admin/summary` | 200, toplam ve etkin üye sayısı. Rol yetersizse 403 |
| `POST /logout` | 204, tarayıcı çerezi silinir ve oturum geçersizleşir |

Profilin istek sahibine ait olduğu oturumdan belirlenir. Profil isteği farklı bir kullanıcı kimliği kabul etmez. Şema dışı alanlar 422 ile reddedilir. Hesap etkinliği ve rol her korumalı istekte MongoDB'den okunur. Oturum kapalıyken korumalı istekler 401 döndürür.

[Kurulum modülü](../backend/accounts/schema.py) yerel `cinenexus` içinde iki koleksiyon yönetir. Katalog ETL'sinin doğruladığı 18 koleksiyon bu işlemden bağımsızdır.

- `users` içinde kullanıcı adı ve e-posta ayrı benzersiz indeksler taşır. Kayıt tarihi, son giriş, profil, rol, etkinlik, doğrulama durumu ve Argon2id özeti saklanır. Saklanan parola özeti API yanıtlarına dahil edilmez.
- `user_sessions` içinde oturumun rastgele kimliğinin SHA-256 özeti, hesap kimliği ve bitiş zamanı bulunur. Bitiş alanında TTL, hesap kimliğinde arama indeksi vardır. Süre dolduğunda erişim hemen reddedilir. Arka plandaki temizliğin tamamlanması beklenmez.

Gerçek sunucu açılışında koleksiyonlar ve indeksler kontrol edilir. Eksik yapı kurulur. Uyumsuz şema varsa sunucu mevcut kayıtları değiştirmeden durur. Elle kontrol için proje kökünde aşağıdaki komut kullanılabilir.

```powershell
.\venv\Scripts\python.exe -m backend.accounts.schema
```

## Yerel çalışma ve güvenlik sınırları

- Python bağımlılıkları [requirements.txt](../requirements.txt) içinde sabitlenmiştir. Eksikse proje kökünde `.\venv\Scripts\python.exe -m pip install -r requirements.txt` çalıştırılır.
- Parola politikası en az 15 karakterdir. Özetleme için Argon2id, 64 MiB bellek, üç tur ve iki paralel iş hattı kullanılır. Aynı anda en çok iki parola işlemi yapılır. Karar için [NIST parola rehberi](https://pages.nist.gov/800-63-4/sp800-63b.html) ve [OWASP parola saklama rehberi](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) incelendi.
- İmza algoritması HS256 ile sabittir. Bitiş, üretim zamanı, yayıncı, hedef, hesap ve oturum kimliği denetlenir. [PyJWT doğrulama seçenekleri](https://pyjwt.readthedocs.io/en/stable/api.html) ve [FastAPI kimlik doğrulama örneği](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/) temel alındı.
- Yerel `.env` içinde `JWT_SECRET_KEY`, `JWT_ALGORITHM` ve `ACCESS_TOKEN_EXPIRE_MINUTES` kullanılır. Mevcut kurulumda bitiş süresi 60 dakikadır. İmza anahtarı sunucuda kalır. Başka bir kurulumda ayar boşsa süreç başına rastgele geçici anahtar üretilir ve yeniden başlatma eski oturumları geçersiz kılar. Kısa anahtar ve desteklenmeyen algoritma reddedilir.
- Tarayıcı çerezi HttpOnly, SameSite Strict ve API yoluyla sınırlıdır. JavaScript depolamasına JWT yazılmaz. Kimlik bilgisi içeren yanıtlar önbelleğe alınmaz. Değişikliklerde JSON ve uygulamaya özel istek başlığı aranır. Tanınmayan tarayıcı kökenleri reddedilir. [OWASP oturum](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) ve [CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) rehberleri incelendi.
- Kayıt ve giriş işlemleri tek yerel süreçte toplam 12 deneme / 60 saniye ile sınırlıdır. Sınır dolarsa 429 döner. Bu yerel HTTP kurulumu için Secure çerez seçeneği kapalıdır. HTTPS isteğinde etkinleşir. Dış yayın, dağıtık hız kontrolü ve çok sunuculu kurulum doğrulanmadı.

## Testler

Önce sentetik FastAPI ve [arayüz testleri](frontend.md) çalıştırılır.

```powershell
.\venv\Scripts\python.exe -m pytest tests/test_accounts.py -q
```

İsteğe bağlı [yerel üyelik testi](../tests/integration/test_accounts_local.py) için MongoDB, FastAPI, Vite ve Chrome gerekir. [Tarayıcı akışı](../frontend/tests/accounts-local.mjs) rastgele üretilmiş tek bir geçici standart kullanıcıyla çalışır. Hesap ve bu kullanıcıya bağlı oturumlar test sonunda temizlenir. Test başlamadan önce aynı kullanıcı adının bulunmadığı doğrulanır.

```powershell
$env:CINENEXUS_ACCOUNTS_TEST = "1"
try {
    .\venv\Scripts\python.exe -m pytest tests/integration/test_accounts_local.py -m accounts_local -q -rs
} finally {
    Remove-Item Env:CINENEXUS_ACCOUNTS_TEST
}
```
