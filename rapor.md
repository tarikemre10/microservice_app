# Rapor Notları – Kararlar, Sorunlar ve Rapora Eklenecekler

Bu dosya projenin **karar günlüğüdür**. Her aşamada güncellenir ve Aşama 18–19'da yazılacak Word raporunun ham malzemesidir.

- **Bölüm 1:** Verilen kararlar ve gerekçeleri
- **Bölüm 2:** Karşılaşılan sorunlar ve çözümleri
- **Bölüm 3:** Rapora eklenecekler (ödevin istediği bölümlere göre)

Kaynak: Chris Richardson, *Microservices Patterns* (Manning, 2019). Parantez içindeki sayfa numaraları bu kitaba aittir.

---

## 1. Kararlar ve gerekçeleri

### 1.1 Proje düzeyi (planlama)

| # | Karar | Değerlendirilen alternatifler | Gerekçe |
|---|---|---|---|
| K1 | Konu: **restoran paket servis sistemi**, kitaptaki FTGO örneği temel alınarak | E-ticaret, sohbet uygulaması | Raporun her bölümünün kitapta karşılığı var (Böl. 2: ayrıştırma, Böl. 4: saga, Böl. 5: aggregate, Böl. 7: CQRS, Böl. 8: gateway, Böl. 11: gözlemlenebilirlik). Önceki CQRS ödevi de FTGO'nun Order History görünümüne dayanıyordu. Elimizdeki e-ticaret projesi sadece CRUD ve senkron REST'ti; sohbet uygulaması ise 5 servise doğal olarak bölünmüyordu. |
| K2 | `full-stack-fastapi-template` **servis iskeleti (chassis)** olarak kullanılır, olduğu gibi kullanılmaz | Template'in üzerine doğrudan yazmak | Template bir monolit (tek backend, tek DB). Üzerine yazılsaydı sonuç mikroservis olmazdı. Kitabın *Microservice chassis* deseni (s. 379) ortak altyapının bir iskeletten alınmasını önerir. Template MIT lisanslı; README'de ve `THIRD_PARTY_NOTICES.md`'de kaynak gösterildi (K157). |
| K3 | Ayrı klasör (`microservice_app/`), template'ten seçerek kopyalama | Template klasöründe çalışmak | Yapı uymuyordu (tek backend). Gereksiz dosyaları temizlemek kopyalamaktan uzun sürerdi. Ayrıca kendi katkımız ve template'ten gelen parçalar net ayrışıyor ve kendi git geçmişimiz oluyor. |
| K4 | Dil: **Python + FastAPI** | Java/Spring Boot, Node.js | Template Python. Daha hızlı geliştirme, arayüz ve Docker kurulumu hazır. 9 günlük süreye uygun. |
| K5 | Broker: **Kafka (KRaft)** + Kafka UI | RabbitMQ (hocanın örneği) | Event'ler kalıcı bir log'da tutulur. Böylece CQRS görünümü event'ler baştan okunarak yeniden kurulabilir (replay). Partition ve consumer group ile ölçekleme yapılabilir. KRaft modu Zookeeper'a ihtiyaç duymaz. |
| K6 | **Transactional outbox + idempotent consumer** | DB'ye yazdıktan sonra doğrudan publish | Doğrudan publish'te DB yazımı ile mesaj gönderimi arasında çökme olursa mesaj kaybolur. Outbox ile ikisi aynı DB transaction'ında olur (Böl. 3, s. 98). Kafka en az bir kez (at-least-once) teslim ettiği için alıcılar tekrar gelen mesajı yok sayar. |
| K7 | Outbox taşıma: **Polling publisher** | Debezium CDC (transaction log tailing) | Ek container ve Postgres logical replication ayarı gerektirmez, hata ayıklaması kolaydır. Debezium iyileştirme önerisi olarak yazılacak. |
| K8 | **6 iş servisi** (Consumer, Restaurant, Order, Kitchen, Accounting, Delivery) + Auth + Order History | Delivery olmadan 5 servis | Kurye akışı sistemi tamamlıyor. CQRS görünümü de teslimat durumunu içeriyor (kitaptaki Order History gibi). |
| K9 | Order History için **MongoDB** | PostgreSQL, Elasticsearch | Siparişin birleşik görünümü tek bir doküman olarak doğal biçimde saklanır. Okuma modeli için ayrı bir veri deposu seçmek CQRS'in temel argümanıdır (kitapta DynamoDB kullanılıyor). Polyglot persistence'ı da gösterir. |
| K10 | **Orkestrasyon tabanlı saga** (Order Service içinde) | Koreografi | Kitap karmaşık sagalar için orkestrasyonu önerir (Böl. 4.2). Akış tek bir yerde görülür, test edilir ve videoda anlatılır. Servisler arasında döngüsel bağımlılık oluşmaz. |
| K11 | API Gateway: **sadece Traefik** | Traefik + kendi FastAPI gateway'imiz; sadece kendi gateway'imiz | Kod yerine konfigürasyon; yönlendirme, ForwardAuth, rate limit ve CORS hazır geliyor. API composition gerekmiyor çünkü birleşik sorguyu CQRS (Order History) karşılıyor. |
| K12 | Service discovery: **Docker provider** | Consul (hocanın örneği) | Kitaptaki "platform tarafından sağlanan server-side discovery" ve "3rd party registration" desenleri (s. 85). Ek bileşen ve kayıt kodu gerekmez. Kubernetes de aynı mantıkla çalışır. Servisler arası iletişim zaten Kafka üzerinden olduğu için discovery sadece gateway → servis yönünde gerekiyor. |
| K13 | **Ayrı auth servisi + Traefik ForwardAuth** | Login'in Consumer servisinde olması; her servisin JWT'yi kendisi doğrulaması | Kitaptaki *Access token* deseni (s. 354): kimlik doğrulama gateway'de merkezi yapılır, servisler kullanıcı bilgisini header'dan alır. Müşteri, restoran ve kurye rollerinin hepsi aynı yerden giriş yapar. Consumer servisi yalnızca kendi iş mantığıyla kalır. |
| K14 | Gözlemlenebilirlik: **health + JSON log + correlation id + OpenTelemetry/Jaeger** | Minimal (sadece health); tam (Prometheus/Grafana + Loki/ELK) | Bir siparişin tüm servislerdeki yolu tek ekranda görülür (Böl. 11). Tam paket 3–4 container daha eklerdi; makinenin RAM'i kısıtlı. |
| K15 | **Redis cache**: restoran/menü okumaları | Cache yok | En sık okunan veri restoran ve menü listesi. Ödev metninde "tampon bellek" geçiyor; performans gereksinimini karşılıyor. |
| K16 | Test: **unit + uçtan uca saga testleri + GitHub Actions CI** | Contract testleri de; sadece unit | Saga akışları otomatik doğrulanır. Contract testleri iyileştirme önerisi olarak yazılacak. |
| K17 | Arayüz: **rol bazlı ekranlar** (müşteri, restoran, kurye) | Sadece müşteri ekranı | Tüm akış videoda arayüzden gösterilebilir. |
| K18 | Rapor: **Word (.docx)**, diyagramlar PlantUML | LaTeX, Markdown→PDF | Kolay düzenlenir, hocaya doğrudan verilebilir. |

### 1.2 Aşama 0 – Domain analizi

| # | Karar | Gerekçe |
|---|---|---|
| K19 | Ödeme reddi **test kart numarasıyla** simüle edilir (`4000 0000 0000 0002`) | Gerçekçi ve demoda tek tıkla gösterilebilir. Compensation senaryosunu tetikler. |
| K20 | Kurye **otomatik atanır**; müsait kurye yoksa teslimat bekler | Kitaptaki `scheduleDelivery()` modeli. |
| K21 | Restoranı restoran rolündeki kullanıcı **kendisi oluşturur**; demo için seed verisi de olur | Menü değişikliği event'leriyle Order servisindeki menü kopyasının güncellenmesi canlı gösterilebilir. |
| K22 | **Cancel Order Saga** eklendi: sadece restoran kabul etmeden önce iptal | Kitaptaki *semantic lock* karşı önlemi (`*_PENDING` durumları, s. 131) gösterilir. İkinci bir saga raporu zenginleştirir. |
| K23 | Sadeleştirmeler: tek restoranlı sipariş, serbest metin adres, servis bölgesi/teslimat saati kontrolü yok, kurye konum takibi yok. Minimum sipariş tutarı **kalır**. | Kapsamı 9 güne sığdırmak. Minimum tutar, senkron doğrulamayı (saga başlamadan red) göstermek için tutuldu. |
| K24 | Servisler arasında **hiç senkron HTTP çağrısı yok**; tüm işbirliği Kafka ile | Servisler birbirinin ayakta olmasına bağımlı olmaz (dayanıklılık). Başka servise ait veriye ihtiyaç duyan servis, verinin bir kopyasını event'lerle tutar (ör. Order'daki menü kopyası). |
| K25 | Müşteri ve kurye profilleri `UserRegistered` event'iyle **otomatik oluşur** | Kayıt tek noktadan (auth) yapılır, diğer servisler event'le haberdar olur. |
| K26 | Order durumları kitaptaki gibi **sadece onay/iptal** (`APPROVAL_PENDING`, `APPROVED`, `REJECTED`, `CANCEL_PENDING`, `CANCELLED`) | Hazırlık ve teslimat ilerlemesi Kitchen/Delivery'ye aittir. Müşterinin gördüğü birleşik durumu Order History (CQRS) üretir. |
| K27 | Teslimat, restoran **kabul edince** oluşur. Kurye aynı anda tek teslimat taşır. "Teslim aldım" ancak ticket hazırsa yapılabilir. | İptal sadece kabulden önce yapılabildiği için teslimat iptali gerekmez. |
| K28 | Order History durumu **ulaşılan en ileri aşamaya** göre hesaplanır; kurye bilgisi ayrı alanda tutulur | Event'ler farklı topic'lerden sırasız gelebilir (bkz. S1). |

### 1.3 Aşama 1 – Altyapı

| # | Karar | Gerekçe |
|---|---|---|
| K29 | **Tek PostgreSQL sunucusu, servis başına ayrı veritabanı ve kullanıcı** | Makinede 15 GB RAM vardı ve sadece ~3 GB boştu; 7 ayrı Postgres container'ı fazla olurdu. Servis kullanıcısı başka servisin veritabanına bağlanamaz (`REVOKE CONNECT`), yani *database per service* mantıksal olarak korunur. Üretimde ayrı sunuculara taşınabilir. |
| K30 | Kafka topic'leri **init container** ile açılır: 9 topic, 3'er partition; otomatik topic oluşturma **kapalı** | Topic listesi kodda açıkça görünür. Yazım hatasıyla yanlış topic açılması engellenir. 3 partition, servisleri çoğaltınca paralel tüketimi mümkün kılar. |
| K31 | Araç arayüzleri **ayrı portlarda** (Traefik 8095, Kafka UI 8081, Jaeger 16686) | `*.localhost` alt alan adları bazı sistemlerde sorun çıkarabilir. |
| K32 | Kafka heap 384 MB, container'lara **bellek sınırı** | RAM kısıtı. Tüm altyapı ~1 GB ile çalışıyor. |
| K33 | Şifreler `.env`'de, `make env` ile **rastgele üretilir**; `.env` git'e girmez | Varsayılan şifre ile çalışan bir sistem olmaz. Gizli bilgiler repoya girmez. |
| K34 | Şimdilik **yerel git**; GitHub Aşama 15'te açılacak | CI aşamasına kadar uzak repoya gerek yok. |

### 1.4 Aşama 2 – Ortak chassis

| # | Karar | Gerekçe |
|---|---|---|
| K35 | **SQLAlchemy 2.0 async + asyncpg** | Kafka istemcisi (aiokafka) async. HTTP, consumer ve outbox poller aynı event loop'ta çalışacak. SQLModel'in async desteği zayıf. |
| K36 | **uv workspace**: tek `pyproject.toml` + tek `uv.lock`, ortak kod `libs/common` | Tek bağımlılık sürümü olur, kod kopyalanmaz. Her servisin Docker imajı sadece kendi paketini ve ortak kütüphaneyi içerir. |
| K37 | Chassis **gerçek auth servisinin iskeletiyle** doğrulandı | Sonradan atılacak örnek kod yazılmadı. |
| K38 | Servis uçları kendi prefix'i altında (`/api/auth/...`); Traefik **prefix'i silmez** | Swagger ve OpenAPI de gateway üzerinden doğru adreste çalışır. |
| K39 | **Correlation id**: `X-Request-ID` varsa kullanılır, yoksa üretilir; log'a ve cevaba eklenir | Bir isteğin loglardaki izi takip edilebilir. Aşama 3'te Kafka mesaj header'larına da taşınacak. |
| K40 | Health: `/health/live` (süreç) ve `/health/ready` (DB vb.) | Kitaptaki *Health check API* (s. 366). Compose ve ileride orkestratörler ready ucunu kullanır. |
| K41 | Container açılışında önce `alembic upgrade head`, sonra uygulama | Template'teki `prestart.sh` mantığı. Şema servisle birlikte sürümlenir. |
| K42 | Tüm Python servisleri için **tek Dockerfile** ve tek `start.sh` | Tekrar yok; yeni servis eklemek compose'a bir blok eklemekten ibaret. |
| K43 | İstek logunu chassis middleware'i yazar; healthcheck istekleri **DEBUG** seviyesinde | 10 saniyede bir gelen healthcheck logları gerçek trafiği boğmasın. |
| K44 | **Python 3.13** (3.14 yerine) | Bkz. S5. |

### 1.5 Aşama 3 – Mesajlaşma

| # | Karar | Değerlendirilen alternatifler | Gerekçe |
|---|---|---|---|
| K45 | Proje adı **Food Delivery App** (kodda `fooddelivery`, ortak paket `fd_common`). Kitaptaki FTGO örneği sadece kaynak olarak anılır. | FTGO adını kullanmak | Proje kitabın örneğinin kopyası değil, o örnekten yola çıkan kendi tasarımımız. |
| K46 | Kafka istemcisi: **aiokafka doğrudan**, üstüne kendi ince katmanımız | FastStream | Outbox, idempotency ve elle offset commit tamamen bizim kontrolümüzde; raporda iç işleyiş açıkça anlatılabilir. |
| K47 | Tüm mesajlar için **ortak zarf (envelope)**: `message_id`, `type`, `kind` (event/command/reply), `source`, `occurred_at`, `payload`, `request_id`; komutlarda `saga_id` + `reply_to`, cevaplarda `saga_id` + `outcome` | Her mesaj türü için serbest JSON | Tek consumer kodu her mesajı işleyebilir. Kitaptaki komut/cevap modeli (Böl. 3–4) zarfa gömülü. `message_id` idempotency'nin, `saga_id` saga'nın anahtarı. |
| K48 | Kafka mesaj anahtarı = **aggregate id** (komutlarda saga id) | Anahtarsız (round-robin) | Aynı anahtar aynı partition'a gider; bir siparişin mesajları sırayla işlenir. |
| K49 | **Gönderme = outbox'a yazma** (`publish_event`, `send_command`, `reply`); doğrudan Kafka'ya yazan API yok | Servislerin producer'ı doğrudan kullanması | Yanlışlıkla outbox'ı atlayan kod yazılamaz; transactional messaging her yerde garanti. |
| K50 | Outbox'ı **tek yayıncı** taşır: Postgres **advisory lock**'u alan kopya lider olur, düşerse kilit bağlantıyla birlikte serbest kalır ve diğeri devralır | Paralel yayın (`SKIP LOCKED`) | Aynı aggregate'in mesajlarının gönderim sırası korunur (saga için kritik). Ek koordinasyon bileşeni (ZooKeeper vb.) gerekmez. |
| K51 | Yayınlanan outbox satırları **işaretlenir** (`published_at`), 1 günden eskiler 5 dakikada bir silinir | Yayınlanınca hemen silmek | Hata ayıklama ve demoda outbox tablosu gösterilebilir. Tablo büyümez. |
| K52 | Producer `acks=all` + `enable_idempotence=True` | Varsayılan ayarlar | Broker'ın mesajı yazdığı onaylanmadan "gönderildi" sayılmaz; yeniden denemelerde Kafka'da kopya oluşmaz. |
| K53 | Consumer: `processed_messages` kaydı + handler **aynı DB transaction'ında**, Kafka offset'i **DB commit'inden sonra elle** commit edilir | Otomatik offset commit | At-least-once teslim + tekrarların atlanması = etkin olarak tam bir kez işleme. Handler hata verirse hem iş verisi hem de handler'ın yazdığı outbox satırları geri alınır. |
| K54 | Handler hatası: 3 deneme (artan bekleme), sonra loglanıp geçilir | Sonsuz deneme; hemen DLQ | Sonsuz deneme partition'ı kilitler. DLQ ve retry topic'i Aşama 12'de eklenecek. |
| K55 | Correlation id mesajla taşınır: gönderirken `request_id` zarfa ve header'a yazılır, alan taraf contextvar'a geri yükler | Sadece HTTP'de correlation id | Bir HTTP isteğinin tetiklediği tüm mesajlar ve handler logları aynı id ile izlenir. |
| K56 | Outbox tabloları ortak `Base` üzerinde; her servis migration'ında `create_messaging_tables()` çağırır | Her servisin tabloyu kendisinin tanımlaması | Şema tek yerde; her servisin kendi veritabanında kendi outbox'ı olur (database per service bozulmaz). |
| K57 | Servisler `kafka-init` başarıyla bitmeden başlamaz (`service_completed_successfully`) | Sadece Kafka healthy olmasını beklemek | Otomatik topic oluşturma kapalı olduğu için topic'ler hazır olmadan consumer başlamamalı. |
| K58 | Entegrasyon testleri **çalışan compose altyapısını** kullanır; her test geçici DB ve rastgele topic açıp siler, altyapı yoksa atlanır | Testcontainers | Ek bağımlılık ve RAM maliyeti yok. Testler gerçek Postgres (advisory lock, `ON CONFLICT`) ve gerçek Kafka davranışını doğrular. |

### 1.6 Aşama 4 – Auth servisi ve gateway güvenliği

| # | Karar | Değerlendirilen alternatifler | Gerekçe |
|---|---|---|---|
| K59 | **ForwardAuth tüm rotalarda, "yumuşak" doğrulama:** token yoksa istek anonim geçer, token geçerliyse `X-User-Id`/`X-User-Role` eklenir, geçersizse gateway 401 döner. Hangi ucun giriş istediğine servis karar verir. | Gateway'de katı doğrulama (public uçlar için ayrı Traefik router'ları) | Katı modelde her servis public ve özel rotalarını ayrı router'larla tanımlamak zorunda kalırdı (ör. `GET /restaurants` public, `GET /restaurants/mine` özel). Yumuşak modelde label'lar sade, public/özel ayrımı kodda tek yerde durur. Güvenlik kaybı yok: Traefik `authResponseHeaders` listesindeki header'ları her istekte siler ve yeniden yazar, istemci sahteleyemez (curl ile doğrulandı). |
| K60 | **Tek access token** (JWT HS256, 8 saat), refresh token yok | Kısa ömürlü access + DB'de refresh token | Demo ve 9 günlük süre için yeterli; template'in modeliyle aynı. Refresh token iyileştirme önerisi. |
| K61 | Login **OAuth2 password form** (`POST /api/auth/login`, `username` = e-posta) | JSON body | Tüm servislerin Swagger'ındaki "Authorize" butonu doğrudan çalışır; chassis `oauth2_scheme`'i tokenUrl `/api/auth/login` ile her servise ekler. |
| K62 | JWT secret'ı **yalnızca auth servisi** bilir; diğer servisler token görmez, sadece header okur | Her servisin JWT'yi kendisi doğrulaması | Secret tek yerde; yeni servise kimlik eklemek `fd_common.security` dependency'sini kullanmaktan ibaret. Doğrulama ucu DB'ye gitmez (stateless), her istekte hızlıdır. |
| K63 | Parola hash: **argon2id** (pwdlib, template'ten), OWASP minimum parametreleri (19 MiB, 2 tur) | Varsayılan argon2 (64 MiB), bcrypt | Container bellek sınırı 192 MB; eşzamanlı girişlerde 64 MiB'lık hash'ler belleği zorlardı. Kullanıcı yokken de sahte hash doğrulanır: yanıt süresinden e-postanın kayıtlı olup olmadığı anlaşılamaz. |
| K64 | Kayıtta `User` satırı ve `UserRegistered` event'i **aynı transaction'da** (outbox) | Kayıttan sonra doğrudan publish | K6/K49 ile aynı gerekçe; Consumer ve Delivery profilleri event'le kesin oluşur. |
| K65 | Kullanıcı id'si UUID; e-posta küçük harfe çevrilip tekil tutulur. Eşzamanlı aynı e-posta kaydını unique kısıtı yakalar (409). | Otomatik artan id | UUID event'lerde ve diğer servislerde çakışmasız anahtar olur. |
| K66 | Ortak test yardımcıları `fd_common.testing`'e taşındı (geçici DB, altyapı yoksa atlama) | Her servisin kendi fixture'ı | Sonraki servislerin testleri aynı kodu kullanır. |
| K67 | Altyapı container'larına `restart: unless-stopped` | Sadece servislerde restart | Bkz. S10. |

### 1.7 Aşama 5 – Consumer ve Restaurant servisleri

| # | Karar | Değerlendirilen alternatifler | Gerekçe |
|---|---|---|---|
| K68 | `VerifyConsumer`: profil yoksa `CONSUMER_NOT_FOUND`, `active=false` ise `CONSUMER_SUSPENDED` ile FAILURE; değilse SUCCESS. Müşteri kendini askıya alamaz; demo için askıdaki müşteri seed verisiyle gelecek. | Sipariş tutarı limiti; ikisi birden | Kitaptaki "müşteri var ve sipariş verebilir mi" kontrolüne en yakın model. Salt okuma adımı, compensation gerektirmez. |
| K69 | Müşteri profili `UserRegistered`'dan oluşur; yalnızca `customer` rolü için. Eklemede `ON CONFLICT DO NOTHING`. | – | Aynı kullanıcı farklı `message_id` ile tekrar gelse bile tek profil olur (iş seviyesinde de idempotent). |
| K70 | Restoran bilgileri (ad, adres, minimum tutar) oluşturulduktan sonra **değişmez**; yalnızca menü düzenlenir. | `RestaurantUpdated` event'i | Order, Kitchen ve Delivery'nin dinleyeceği bir event daha gerekirdi. İyileştirme önerisi. |
| K71 | Her restoran kullanıcısının **tek restoranı** olur (`owner_user_id` unique, ikinci istek 409). | Çok restoranlı sahip | Domain modelindeki `User 1 — 0..1 Restaurant`. Kitchen'daki sahiplik kontrolü basitleşir. |
| K72 | Menü **tamamen değiştirilir** (`PUT .../menu`): id'li ürün güncellenir, id'siz eklenir, listede olmayan silinir. `MenuRevised` tam menüyü taşır. | Ürün bazında ekle/sil/güncelle uçları ve event'leri | Order'daki menü kopyası tek adımda değiştirilir. Event'ler sırasız ya da tekrar gelse bile sonuç aynıdır. Ürün id'leri korunduğu için eski siparişlerin referansları bozulmaz. |
| K73 | Para DB'de `NUMERIC(10,2)`, API ve event'lerde **ondalık metin** (`"125.50"`). Girdi 2 haneye yuvarlanır, en fazla 2 ondalığa izin verilir. | float | Float yuvarlama hataları para hesabında kabul edilemez. JSON'da metin olarak taşımak hassasiyeti korur. |
| K74 | **Cache-aside** (Redis): liste (`restaurant:list`) ve detay (`restaurant:{id}`) okunurken önce cache'e bakılır, 5 dk TTL. Restoran oluşunca liste, menü değişince detay anahtarı DB commit'inden **sonra** silinir. | Write-through; cache yok | Kitapta cache bir desen olarak ayrıca geçmiyor, ama ödev "tampon bellek" istiyor. Commit'ten sonra silmek, cache'e commit edilmemiş verinin yazılmasını önler. |
| K75 | Redis hatası isteği **bozmaz**: kısa zaman aşımı (0,5 sn), hata loglanır, istek DB'den karşılanır. Redis readiness kontrolüne eklenmedi. | Redis'i zorunlu bağımlılık yapmak | Cache bir hızlandırıcıdır, bağımlılık değildir (dayanıklılık). Redis düşünce servis `not ready` olursa Traefik trafiği keser; bu istenmez. |
| K76 | Ortak test yardımcıları genişletildi: `api_client` (uygulama + geçici DB + HTTP istemcisi), `as_user` (gateway header'ları). Cache testlerinde bellekte çalışan sahte Redis kullanıldı. | Her servisin kendi fixture'ı; fakeredis paketi | Tekrar yok. Sahte Redis, cache davranışını (isabet, silme, Redis düşükken DB'ye dönme) ek bağımlılık olmadan test eder. |

### 1.8 Aşama 6 – Order servisi (domain)

| # | Karar | Değerlendirilen alternatifler | Gerekçe |
|---|---|---|---|
| K77 | Kart numarasından **yalnızca son 4 hane** saklanır; tam numara doğrulanıp (16 hane, boşluk/tire temizlenir) atılır, event'lere de girmez. Aşama 7'deki red kuralı "**sonu 0002 ile biten kart**" olacak. | Tam numarayı saga durumunda ve `AuthorizeCard` komutunda taşıyıp saga bitince silmek | Gereksinimlerdeki "kartın yalnızca son 4 hanesi saklanır" kuralı korunur; outbox ve Kafka'da tam numara kalmaz. Ödeme simülasyon olduğu için son 4 hane yeterli. |
| K78 | Durum makinesi ve sipariş kuralları DB'den bağımsız **saf domain modülünde** (`domain.py`): geçiş tablosu + `next_state`, `build_order`. `Order` modelinin `approve/reject/begin_cancel/confirm_cancel/undo_cancel` metotları bu tabloyu kullanır; tablodaki 5 geçiş dışındaki her geçiş `UnsupportedStateTransition` verir. | Durum kontrollerinin API/saga koduna dağılması | Kitaptaki aggregate yaklaşımı (Böl. 5): iş kuralları tek yerde, DB'siz unit test edilir. Aşama 8'deki saga bu metotları çağırır. |
| K79 | **Fiyat ve ürün adı sunucuda belirlenir:** istemci yalnızca ürün id'si ve miktar gönderir; fiyat Order'daki menü kopyasından alınır. Aynı ürün birden fazla satırda gelirse miktarlar toplanır (ürün başına 1–20 adet). | İstemcinin fiyat göndermesi | İstemci fiyatı manipüle edemez. Siparişte fiyat ve ad **anlık kopya** olarak saklanır; menü sonradan değişse de eski sipariş bozulmaz. |
| K80 | Order, restoran menüsünün **kopyasını (replica)** `RestaurantCreated`/`MenuRevised` ile tutar (`order_restaurants`, `order_menu_items`); sipariş anında Restaurant servisine çağrı yapılmaz. Menü her event'te silinip yeniden yazılır. | Sipariş anında Restaurant'a senkron HTTP çağrısı | Restaurant servisi kapalıyken de sipariş verilebilir (dayanıklılık); servisler arası senkron bağımlılık yok (services.md §3). Bedeli eventual consistency: yeni açılan restoran birkaç yüz ms boyunca 404 dönebilir. |
| K81 | `POST /api/orders` opsiyonel **`Idempotency-Key`** header'ı alır. Aynı müşteri aynı anahtarla tekrar gönderirse yeni sipariş açılmaz, ilk sipariş 200 ile döner. `(consumer_id, idempotency_key)` unique kısıtı eşzamanlı istekleri de yakalar. | Önlem almamak | Ağ hatası sonrası yeniden deneme ya da çift tıklama iki sipariş ve iki saga başlatmaz. Kafka tarafındaki idempotent consumer'ın HTTP tarafındaki karşılığı. |
| K82 | Sipariş, satırları ve `OrderCreated` **tek transaction'da** yazılır (outbox, key = orderId). Saga başlatma Aşama 8'de aynı transaction'a eklenecek. | Event'i saga ile birlikte Aşama 8'de eklemek | Order History (Aşama 10) bu event'i şimdiden alabilir; Aşama 8 yalnızca saga'yı ekler. |
| K83 | Başka müşterinin siparişi istendiğinde **404** döner (403 değil). | 403 | Siparişin var olup olmadığı dışarıya sızdırılmaz. |

### 1.9 Aşama 7 – Kitchen ve Accounting servisleri

| # | Karar | Değerlendirilen alternatifler | Gerekçe |
|---|---|---|---|
| K84 | **Ticket id = order id**; ödeme kaydının anahtarı da order id | Ticket'a ayrı UUID, order_id ayrı alan | Kitaptaki FTGO ile aynı. `CreateTicket` tekrar gelirse doğal olarak tek ticket kalır; Delivery ve Order History eşleştirme tablosu tutmaz. |
| K85 | Restoran kabulde **mutlak hazır olma saati** girer (`ready_by`, saat dilimli ISO). Gelecekte ve en fazla 24 saat sonra olmalı. | Hazırlama süresi (dakika) | R3 hikâyesine birebir uyar ("hazır olacağı saati belirterek"). Saat dilimi zorunlu tutularak yanlış yorum engellenir. |
| K86 | Komutlar ve restoran işlemleri **iş seviyesinde idempotent**: ticket eylemin hedef durumundaysa değişiklik yapılmaz, SUCCESS döner, event ikinci kez yayınlanmaz. `AuthorizeCard` sonucu kalıcıdır; tekrar gelen komut yeniden karar vermez. | Sadece `processed_messages`'a güvenmek | Saga bir adımı yeniden denerse ya da restoran çift tıklarsa hata ya da çift event oluşmaz. Ödeme kararı bir kez verilir. |
| K87 | Semantic lock'un uygulanması: ticket'ı değiştiren her işlem (saga komutları ve restoranın kabulü) satırı **`SELECT ... FOR UPDATE`** ile kilitler. `CANCEL_PENDING` ticket kabul edilemez (409), kabul edilmiş ticket iptal edilemez (`TICKET_ALREADY_ACCEPTED`). | Kilitsiz okuma-yazma | Kabul ile iptal aynı anda gelirse yalnızca biri kazanır (S6). Yarış testiyle doğrulandı. |
| K88 | **Retriable adımlar başarısız olmaz:** `ReverseAuthorization` kayıt yoksa ya da zaten geri alınmışsa da SUCCESS döner. | Kayıt yoksa FAILURE | Kitap (Böl. 4.1): pivot sonrası adımlar her zaman tamamlanabilmeli; aksi halde saga takılır. |
| K89 | Saga sürerken (`CREATE_PENDING`) ve saga'da reddedilen (`CREATE_REJECTED`) ticket'lar restorana **gösterilmez**; varsayılan liste aktif durumlardır (`AWAITING_ACCEPTANCE` → `READY_FOR_PICKUP`). | Tüm ticket'ları göstermek | Restoran yalnızca ödemesi onaylanmış siparişleri görür; kartı reddedilen sipariş mutfağa hiç düşmez. |
| K90 | Kitchen, restoran sahipliğini `RestaurantCreated`'dan **kopya** olarak tutar; kopyada olmayan restoran için `CreateTicket` `RESTAURANT_NOT_FOUND` ile başarısız olur. | Ticket'ı sahiplik kontrolü olmadan açmak | Ticket hiçbir restoran kullanıcısına ait olmadan açılmaz. Bedeli: kopyalar arasında gecikme olursa çok yeni bir restoranın ilk siparişi reddedilebilir (pratikte restoran sipariş almadan önce dakikalar geçer). |

### 1.10 Aşama 8 – Create Order ve Cancel Order sagaları

| # | Karar | Değerlendirilen alternatifler | Gerekçe |
|---|---|---|---|
| K91 | **Küçük, bildirimsel saga çerçevesi:** her saga bir adım listesi (komut / yerel işlem / compensation, retriable işareti); ortak `SagaManager` ileri gitmeyi ve geri sarmayı yürütür. | Her saga için elle yazılmış if/else; hazır kütüphane (Eventuate Tram, Temporal) | Kitaptaki saga DSL'ine (Böl. 4.2) benzer; iki saga kısa ve tablo gibi okunur, docs/messaging.md'deki tablolarla birebir eşleşir. Python'da hafif, hazır bir saga kütüphanesi yok; Temporal ayrı bir sunucu gerektirir. |
| K92 | Saga durumu **`saga_instances` tablosunda kalıcı:** adım sırası, yön, durum, beklenen cevap türü, hata nedeni. Saga başlatma, sipariş değişikliği ve ilk komut tek transaction'dadır. | Saga durumunu bellekte tutmak | Servis çökse ya da yeniden başlasa saga kaldığı yerden devam eder (S8 gerçek ortamda doğrulandı). |
| K93 | Cevap işlenirken saga satırı ve sipariş **`FOR UPDATE` ile kilitlenir**; yalnızca beklenen tür kabul edilir, gerisi loglanıp atlanır. | Cevabı türüne bakmadan işlemek | Geç gelen, tekrar gelen ya da eski bir saga'ya ait cevap saga'yı yanlış adıma taşıyamaz. |
| K94 | Pivot'tan sonraki (retriable) bir adım ya da bir compensation FAILURE dönerse saga **`FAILED`** olur ve hata loglanır; otomatik geri sarma yapılmaz. | Sonsuz yeniden deneme; geri sarmaya devam etmek | Bu adımlar tasarım gereği başarısız olmamalı (K88). Olursa bu bir hata ya da veri tutarsızlığıdır ve elle incelenmelidir. Zaman aşımı ve yeniden deneme Aşama 12'de. |
| K95 | `POST /api/orders/{id}/cancel` **202 Accepted** döner, sipariş hemen `CANCEL_PENDING` olur; sonuç asenkron. İptal reddedilirse sipariş `APPROVED`'a döner ve **`cancel_rejection_reason`** dolar. Yeni iptal denemesi nedeni temizler. | Saga bitene kadar HTTP isteğini bekletmek; ayrı `OrderCancelRejected` event'i | İstek servisler arası mesajlaşmaya bağlı kalmaz. Müşteri neden iptal edilemediğini görür; ek event gerekmez. |
| K96 | Yalnızca `APPROVED` sipariş iptal edilebilir; kontrol saga'nın ilk yerel adımında durum makinesiyle yapılır (`begin_cancel`), sipariş satırı kilitlenir. | API'de ayrı durum kontrolü | Kural tek yerde (K78). Eşzamanlı iki iptal isteğinden biri 409 alır. |
| K97 | Order'ın kendi event'leri (`OrderCreated/Approved/Rejected/Cancelled`) ayrı bir modülde (`events.py`) toplandı. | API ve saga kodunda ayrı ayrı yayınlamak | Payload biçimi tek yerde; Order History (Aşama 10) için sözleşme net. |

### 1.11 Aşama 9 – Delivery servisi

| # | Karar | Değerlendirilen alternatifler | Gerekçe |
|---|---|---|---|
| K98 | Teslimat adresi **`OrderCreated`'dan** alınır: Delivery `order.events`'i dinler ve adresi kendi kopyasında tutar. `TicketAccepted` adresten önce gelirse adres sonradan doldurulur. | Adresi `CreateTicket` → ticket → `TicketAccepted` ile taşımak | Mutfak, ihtiyacı olmayan müşteri adresini hiç görmez (veri minimizasyonu). Kitchen'da değişiklik gerekmez. Farklı topic'lerden gelen event'lerin sırası garanti olmadığı için iki yönden de doldurulur. |
| K99 | **Delivery id = order id**; teslimat `TicketAccepted` ile açılır, tekrar gelen event yeni teslimat açmaz. | Ayrı UUID | K84 ile tutarlı; Order History ve Kitchen teslimatı sipariş id'siyle bulur. |
| K100 | Atama politikası: müsait ve elinde teslimat olmayan kuryelerden **`idle_since`'i en eski olan**; boşa çıkan kuryeye **en eski bekleyen** teslimat (FIFO). Bir kurye aynı anda tek teslimat taşır. Müsait olmayan kurye elindeki teslimatı bitirebilir ama yeni teslimat almaz. | Rastgele seçim | İş kuryeler arasında adil dağılır; sonuç belirlenimci olduğu için test edilebilir. |
| K101 | Atama yapan her transaction (yeni teslimat, kurye müsait oldu, teslim etti) **tek bir Postgres advisory lock'u** alır (`pg_advisory_xact_lock`). | Yalnızca satır kilidi / `FOR UPDATE SKIP LOCKED` (planlanan) | Satır kilidi yetmez: kurye müsait olurken aynı anda teslimat açılırsa iki transaction da diğerinin commit edilmemiş değişikliğini göremez ve atama kaybolur (S16, ölçüldü). Tek kilit atamaları sıraya sokar; demo ölçeğinde darboğaz değildir. Ölçeklenirken bölge (zone) başına kilit önerilir. |
| K102 | Teslim alma ön koşulu: ticket hazır olmalı (`TicketReadyForPickup` → `ready_for_pickup`); değilse **409**. Başka kuryenin teslimatı 404. Tekrar gelen istek değişiklik yapmaz, event'i iki kez yayınlamaz. | Delivery'nin Kitchen'a senkron sorması | docs/domain.md'deki ön koşul; senkron çağrı yok, bilgi event'le gelir. |
| K103 | Kurye ekranı için `GET /api/delivery/couriers/me` eklendi (profil, müsaitlik, elindeki teslimat ve adresleri). | Yalnızca `deliveries/mine` | Arayüz (Aşama 14) tek istekle kuryenin anlık durumunu gösterir. |

### 1.12 Aşama 10 – Order History servisi (CQRS)

| # | Karar | Değerlendirilen alternatifler | Gerekçe |
|---|---|---|---|
| K104 | Chassis consumer'ı ikiye ayrıldı: `BaseMessageConsumer` (Kafka döngüsü, elle offset commit, yeniden deneme, correlation id) ve `MessageConsumer` (Postgres: `processed_messages` + handler aynı transaction'da). `create_app` consumer'ları DB olmadan da başlatır; servis hook'ları consumer'lardan önce açılır, sonra kapanır. | Order History için ayrı, kopya bir Kafka döngüsü | Ortak davranış (offset, retry, request_id, Aşama 12'deki DLQ) tek yerde kalır; depolamaya özgü olan yalnızca idempotency. Mevcut servisler değişmeden çalıştı (193 test). |
| K105 | Mongo'da idempotency **tek doküman atomikliğiyle**: işlenen message_id'ler dokümanın `applied` alanında; event `{_id, applied: {$ne: id}}` filtreli tek `update_one` (upsert) ile uygulanır, tekrar gelen mesaj `DuplicateKeyError` ile ayırt edilir. | Mongo'da `processed_messages` koleksiyonu + transaction | Compose'daki Mongo tek node; çok dokümanlı transaction replica set ister. Tek doküman güncellemesi transaction'sız da atomiktir. Sipariş başına ~10 event olduğundan liste küçük kalır. |
| K106 | Okuma modelinde sipariş, ticket ve teslimat ilerlemesi **ayrı sıra numaraları** olarak tutulur ve yalnızca `$max` ile artar; gösterilen durum ve Türkçe etiket okuma anında hesaplanır (saf `status.py`). Kurye bilgisi ayrı alan. | Son gelen event'e göre tek `status` alanı | Farklı topic'lerden sırasız gelen event'ler durumu geri alamaz (S1). Etiket mantığı değişirse yeniden kurmaya gerek yoktur. |
| K107 | **Replay:** `make rebuild-order-history` → servisi durdur, `orders` koleksiyonunu sil, `kafka-consumer-groups --reset-offsets --to-earliest`, servisi başlat. | Servis içinde yönetici ucu | Kafka'nın log olarak kullanımını Kafka'nın kendi aracıyla gösterir; ek kod ve yetki modeli gerekmez. Ölçüldü: 126 event ~5 sn'de yeniden işlendi, 14 doküman öncesiyle birebir aynı. Sınır: Kafka saklama süresi (S14). |
| K108 | Mongo istemcisi **pymongo'nun async API'si** (`AsyncMongoClient`, `tz_aware=True`). | Motor | Motor kullanımdan kaldırılıyor (pymongo async'e yönlendiriyor). `tz_aware` olmadan tarihler saat dilimisiz döner. |
| K109 | `OrderCreated`'dan önce gelen event dokümanı **kısmi** oluşturur; `consumerId` gelene kadar müşteriye görünmez (liste ve detay). Liste en yeni önce, `limit/offset` ile sayfalanır; başkasının siparişi 404. | Kısmi kaydı reddedip event'i yeniden denemek | Sıra garantisi olmayan topic'ler arasında event kaybolmaz; OrderCreated gelince kayıt tamamlanır. |

### 1.13 Aşama 11 – Gözlemlenebilirlik

| # | Karar | Değerlendirilen alternatifler | Gerekçe |
|---|---|---|---|
| K110 | Dağıtık izleme için **OpenTelemetry SDK + OTLP/gRPC → Jaeger**. Kurulum chassis'te (`fd_common/tracing.py`); exporter yalnızca `OTEL_EXPORTER_OTLP_ENDPOINT` ayarlıysa kurulur. FastAPI, SQLAlchemy, Redis ve pymongo otomatik enstrümante edilir (Redis/pymongo yalnızca imajda kuruluysa). | Jaeger'ın eski istemci kütüphaneleri; elle span | OTel üreticiden bağımsız standarttır, Jaeger v2 OTLP'yi doğrudan alır. Endpoint yoksa no-op kalır: testler ve yerel çalıştırma Jaeger istemez. |
| K111 | Trace bağlamı Kafka'da **W3C `traceparent` header'ı** olarak taşınır ve mesaj **outbox'a yazılırken** satırın header'larına eklenir; ayrıca kısa bir `"<Tür> send"` PRODUCER span'i açılır. | Zarfa (`Envelope`) alan eklemek; aiokafka enstrümantasyonu | Mesajı polling publisher sonradan, ayrı bir döngüde gönderir; o anda isteğin bağlamı yoktur. Kafka-düzeyi enstrümantasyon bu yüzden yanlış ebeveyn verirdi. Header standarttır, zarf şeması değişmez (kullanıcı kararı). |
| K112 | Consumer span'i yayınlayan span'in **çocuğu** olur (link değil). | Her mesajda yeni trace + span link | Bir siparişin HTTP isteği, saga'nın bütün komut/cevap turları ve event'leri Jaeger'da tek trace olarak görünür: ölçülen trace 8 servis, 92 span (kullanıcı kararı). Restoranın/kuryenin sonraki istekleri kendi trace'lerini başlatır. |
| K113 | **Traefik de izlenir** (`--tracing.otlp`). Trace gateway'de başlar; ForwardAuth çağrısı (auth `/verify`) aynı trace'te görünür. | Yalnızca servisler | Gateway ve yetki kontrolünün süresi de görünür (kullanıcı kararı). |
| K114 | Örnekleme %100, tek istisna: **ebeveyni olmayan CLIENT span'leri atılır** (`DropOrphanClientSpans`, `ParentBased` ile). Health ve `/metrics` istekleri izlenmez. | Her şeyi kaydetmek; oranla örnekleme | Outbox publisher her servis için 0,5 sn'de bir sorgu atar. Bu sorgular kaydedilseydi Jaeger dakikada ~1000 anlamsız trace ile dolardı. Ölçüldü: kök span'lerin tamamı gerçek HTTP istekleri. Demo hacminde %100 sorun değil. |
| K115 | JSON loglara aktif span'in `trace_id`/`span_id`'si eklenir; `request_id` kalır. | Yalnızca request_id | Logdan Jaeger'daki trace'e doğrudan geçilir (`/trace/<id>`). request_id istemciye döner, trace_id iç izdir. |
| K116 | **Metrikler: Prometheus (pull) + Grafana.** Her servis kökte `/metrics` açar; bu uç API önekinin dışındadır, Traefik onu yönlendirmez. Metrikler: HTTP istek sayısı/süresi (route şablonuyla), işlenen mesajlar (ok/duplicate/failed), outbox yayınları; Traefik'in kendi metrikleri. | OTel metrics + collector; push gateway | Kullanıcı isteği; basit tutuldu. `prometheus-client` tek bağımlılıktır. Etiket olarak gerçek yol değil şablon kullanılır (kardinalite). |
| K117 | Prometheus servisleri **Docker DNS ile bulur** (`dns_sd_configs`, tip A). | Statik hedef listesi | `--scale order=3` ile her kopya ayrı hedef olur (Aşama 12'de gösterilecek). Eklenen servis için yalnızca isim listesine bir satır eklenir. |
| K118 | Grafana veri kaynağı ve "Food Delivery – Servisler" panosu **provisioning** ile dosyadan yüklenir; anonim görüntüleme açık (Viewer), admin şifresi `.env`'de. | Panoyu elle kurup dışa aktarmak | `make up` sonrası pano hazırdır, kod olarak versiyonlanır. |
| K119 | **Healthcheck:** Prometheus (`/-/healthy`) ve Grafana (`/api/health`) için eklendi. Jaeger ve Kafka UI'da araç olmadığı için yok (S4). Hiçbir servis Jaeger'a `depends_on` ile bağlanmaz. | Jaeger'a bağımlılık | Gözlemlenebilirlik iş akışını durdurmamalı. Denendi: Jaeger kapalıyken tam akış (sipariş → teslim) çalıştı; exporter yalnızca uyarı logladı. |

### 1.14 Aşama 12 – Dayanıklılık

| # | Karar | Değerlendirilen alternatifler | Gerekçe |
|---|---|---|---|
| K120 | Consumer'da **geçici ↔ kalıcı hata ayrımı**. Geçici (DB/Mongo/ağ bağlantısı) hatalar artan beklemeyle (0,5 → 10 sn) süresiz denenir; kalıcı hatalar 3 denemeden sonra DLQ'ya gider. Sınıflandırma `is_transient()` ile, depolamaya göre alt sınıfta genişletilir. | Her hatayı 3 denemede DLQ'ya atmak | DB birkaç saniye kapalıyken gelen mesajlar DLQ'ya düşer, saga'lar takılırdı (kullanıcı kararı). Ölçüldü: Postgres yeniden başlarken order consumer'ı 2 geçici hata aldı, 6 siparişin 6'sı APPROVED, DLQ boş. |
| K121 | Tek **`dead-letters`** topic'i. Orijinal bayt ve header'lar (`traceparent` dahil) korunur, `dlq.consumer/topic/partition/offset/error/failed_at` eklenir. Bozuk JSON doğrudan DLQ'ya gider. Offset ancak işlendikten ya da DLQ'ya yazıldıktan sonra commit edilir; DLQ'ya yazılamazsa yazılana kadar denenir. | Topic başına `.dlq`; DLQ'yu outbox ile yazmak | Aynı topic'i birden fazla consumer grubu okur; hangi grubun başarısız olduğu header'da. Handler'ın transaction'ı zaten geri alınmıştır, bu yüzden outbox değil producer kullanılır. "Ya işlendi ya DLQ'da": mesaj sessizce kaybolmaz. |
| K122 | Döngü dayanıklılığı: offset commit hatası (uzun bekleme sırasında rebalance) loglanır, döngü durmaz. Çöken consumer döngüsü readiness'te (`consumers`) görünür. | – | Tekrar gelen mesajı idempotent consumer atlar. Sessizce duran bir consumer bulunması en zor arızadır; healthcheck'e bağlandı. |
| K123 | **Saga zaman aşımı adım bazlı politikayla** (`Step.on_timeout`). Create Order'da pivot dahil önceki adımlar `COMPENSATE`: geri sarma zaman aşımına uğrayan **adımın kendisinden** başlar, neden `SAGA_TIMEOUT`. Retriable adımlar, compensation'lar ve Cancel Order `RETRY`: aynı komut yeniden gönderilir. | Hep yeniden göndermek; yalnızca işaretlemek | Müşteri pivot'tan önce sonsuza kadar beklemez. Pivot'tan sonra geri dönüş yoktur, ileri gitmek gerekir. Komutun işlenip işlenmediği bilinmediği için onun compensation'ı da gönderilir (kullanıcı kararı). |
| K124 | `AuthorizeCard`'a **yalnızca zaman aşımında çalışan** bir compensation eklendi: `ReverseAuthorization`. | Kartı açıkta bırakmak | Accounting komutu geç işlerse kart onaylanmış kalırdı. İki komut aynı anahtarla aynı partition'a gider; accounting önce yetkilendirir sonra iade eder. Ölçüldü: ödeme REVERSED, ticket CREATE_REJECTED, sipariş REJECTED (SAGA_TIMEOUT). Normal akışta hiç çalışmaz (sonraki adımlar retriable). |
| K125 | Zaman aşımı **`deadline_at` sütunu + bekçi** ile (`SagaTimeoutWatcher`, 5 sn'de bir, `FOR UPDATE SKIP LOCKED`). Süre env ile ayarlanır (`SAGA_STEP_TIMEOUT_SECONDS`, varsayılan 30). Her zaman aşımı Jaeger'da kendi trace'ini başlatır; `saga_timeouts_total` metriği. | Kafka'ya gecikmeli mesaj; bellek içi zamanlayıcı | Süre DB'de olduğu için servis yeniden başlasa da kaybolmaz. Birden fazla Order kopyasında her saga'yı tek kopya işler; cevap işlenirken (`handle_reply` kilidi) atlanır. Testle doğrulandı. |
| K126 | Gateway **rate limit**: IP başına genel 50/sn (burst 100), login için dakikada 10 (burst 10). Middleware'ler `infra/traefik/dynamic.yml`'de (file provider), login ayrı ve öncelikli bir router. | Servislerde limit | Tek noktada, servislere yük binmeden. Login limiti brute-force'u yavaşlatır (3.5'teki öneri). Ölçüldü: 15 hızlı girişte 10'u 200, 5'i 429 + `Retry-After`. Normal API isteklerinde 429 yok. |
| K127 | Gateway **retry (4 deneme) + kısa bağlantı süresi (1 sn) + aktif health check** (`/health/live`, 2 sn). | Yalnızca retry | Yalnızca retry ile kapanan kopyaya giden istekler 15–30 sn askıda kaldı (S25). Health check'te `/health/ready` değil `/health/live` kullanılır: Kafka/DB kısa süre kapalıyken bütün kopyalar havuzdan çıkıp API tamamen 503 olmasın. |
| K128 | Docker provider **yalnızca bu compose projesini** görür (`constraints=Label(com.docker.compose.project, fooddelivery)`). | – | Makinedeki başka projelerin container'ları Traefik'e karışıyordu (S26). |
| K129 | **Seed API üzerinden** (`make seed`, `scripts/seed.py`): 3 restoran (menüleriyle), 2 müşteri, 2 kurye; ortak demo şifresi. Kayıtlı e-posta ve restoranı olan sahip atlanır; 429 alırsa `Retry-After` kadar bekler. | Doğrudan SQL | Event'ler kopyalara (Consumer, Order, Kitchen, Delivery) normal yoldan ulaşır (kullanıcı kararı). Ölçüldü: 1,7 sn; ikinci çalıştırma hiçbir şey eklemedi. |
| K130 | **Ölçekleme** için kod değişikliği gerekmedi: servislerin host portu yok. Kopyalar arasındaki güvenlik kilitlerle sağlanıyor: outbox lideri (advisory lock), timeout bekçisi (SKIP LOCKED), kurye ataması (advisory lock), consumer group (partition paylaşımı). | – | `--scale order=2 --scale kitchen=2` ile doğrulandı: Traefik 2 server, Prometheus 2'şer hedef, partition'lar iki kopyaya dağıldı. Sipariş akarken bir order kopyası durduruldu: 3 koşuda 36 siparişin 36'sı APPROVED, kullanıcıya hiç hata dönmedi. |

### 1.15 Aşama 13 – Frontend temeli ve müşteri ekranları

| # | Karar | Alternatif | Gerekçe |
|---|---|---|---|
| K131 | Arayüz `full-stack-fastapi-template`'in React frontend'inden **sadeleştirilerek** alındı: Vite, TanStack Router/Query, Tailwind + shadcn/ui bileşenleri, Biome, tema, sidebar, AuthLayout. Çıkarılanlar: openapi-ts istemcisi, Items/Admin/ayarlar/şifre sıfırlama sayfaları, axios, react-table, Playwright. Paket yöneticisi **npm** (template bun kullanıyor). | Sıfırdan; Next.js | Hazır, tutarlı bileşen seti; öğrenme yükü az. Makinede bun yok; npm Node ile geliyor. |
| K132 | Arayüz compose'da **ayrı container** (nginx, 64 MB) ve **gateway arkasında**: `/` → frontend (öncelik 1), `/api` → servisler. Geliştirmede Vite proxy'si aynı düzeni kurar. | Ayrı port + CORS | Aynı origin: CORS ve ayrı adres ayarı gerekmez; rate limit gateway'de (kullanıcı kararı). İçerik özetli dosya adları (`/assets/*`) 1 yıl, `index.html` `no-cache`. |
| K133 | API istemcisi **elle yazılmış, tipli küçük modül** (`src/api/`, fetch). 401'de token silinip girişe gidilir; FastAPI `detail` (metin ya da doğrulama listesi) ve 429 Türkçe mesaja çevrilir. | openapi-ts ile üretim | Yedi servisin OpenAPI şemasını birleştirmek gerekirdi; arayüzün kullandığı uç sayısı az (kullanıcı kararı). |
| K134 | **Sepet istemcide** (localStorage), tek restorana ait. Başka restorandan ürün eklenince onay sorulup sepet sıfırlanır. Hesaplar kuruş cinsinden tam sayı (fiyatlar API'den metin gelir). | Sunucuda sepet servisi | Sipariş tek restorana verilir; sepet onaylanana kadar iş kuralı yok, ek servis gereksiz. Minimum tutar istemcide uyarı + buton pasif, son kontrol yine Order'da (422). |
| K135 | **`Idempotency-Key` sepet başına bir kez** üretilir (`crypto.randomUUID`), sipariş başarılı olunca sepetle birlikte yenilenir. | Her tıklamada yeni anahtar | Çift tıklama ya da ağ hatasından sonra yeniden deneme ikinci sipariş açmaz (K81 arayüzde kullanılıyor). |
| K136 | Durum takibi **polling** (TanStack Query `refetchInterval`, 3 sn); sipariş son duruma (DELIVERED/REJECTED/CANCELLED) gelince durur. Detay okuma modelinden (Order History), iptal düğmesi ve iptal reddi nedeni Order servisinden okunur. Okuma modeli geriden geldiği için ilk 404'ler "Sipariş işleniyor…" gösterilip 1 sn arayla yeniden denenir. | WebSocket / SSE | Ek altyapı ve gateway ayarı gerekmez; 3 sn gecikme sipariş takibi için yeterli. Eventual consistency arayüzde açıkça ele alındı (S19). |
| K137 | **Rol koruması** rota düzeyinde (`beforeLoad`): `me` sorgusu önbellekten okunur, rol uymazsa kullanıcı kendi ana sayfasına gider (müşteri `/restaurants`, restoran `/kitchen`, kurye `/courier`). Sidebar menüsü role göre. | Yalnızca menüyü gizlemek | Doğrudan URL ile de girilemez. Asıl yetki kontrolü yine serviste (X-User-Role). |

### 1.16 Aşama 14 – Restoran ve kurye ekranları

| # | Karar | Alternatif | Gerekçe |
|---|---|---|---|
| K138 | Hazır olma saati **saat seçiciyle** (`<input type="time">`, varsayılan şimdi + 30 dk, 5 dk'ya yuvarlı) girilir, arayüzde mutlak zamana çevrilir (`lib/time.ts`). Geçmiş saat (12 saatten yakın) hata verir ve düğme pasif olur; daha gerideki bir saat ertesi güne sayılır, böylece sonuç hep 24 saat içindedir. Son kontrol backend'de (422). | Dakika düğmeleri (15/30/45/60) | Restoran gerçek bir saat taahhüt eder; API zaten mutlak saat istiyor (K-Aşama 7, kullanıcı kararı). Kural saf fonksiyonda, testli. |
| K139 | Mutfak ve kurye ekranları da **3 sn polling**. Yeni kabul bekleyen ticket ve yeni atanan teslimat için toast bildirimi; ilk yüklemede bildirim yok. | WebSocket / SSE | K136 ile aynı gerekçe. Bildirim, önceki sorgu sonucuyla farkı alarak istemcide üretilir; sunucuya ek yük yok. |
| K140 | **Restoranım** sayfası: restoran yoksa oluşturma formu, varsa bilgiler salt okunur ve menü aynı satır düzenleyicisiyle değiştirilir (id korunur → `PUT menu`). Form doğrulaması backend kurallarıyla aynı (`menuSchema.ts`, tekrar eden ad, fiyat > 0, en az 1 ürün; "45,50" kabul). | Restoran yalnızca seed ile | Yeni kayıt olan restoran sahibi uçtan uca kullanabilir (kullanıcı kararı). Restoran bilgisi değişikliği için backend'de uç yok; kapsam dışı. |
| K141 | Kullanıcı eylemlerinde 409 (ör. müşteri iptal ederken kabul: semantic lock; sıra dışı adım) **toast + listeyi tazeleme** ile gösterilir. Kurye "Teslim aldım" düğmesi restoran hazır demeden pasif (`ready_for_pickup`). | Hata sayfası | Eşzamanlı değişiklikler normal akışın parçası; kullanıcı güncel duruma döner. |
| K142 | Frontend router'ı **`/api`'yi açıkça dışlar** (`PathPrefix(/) && !PathPrefix(/api)`). Arayüz, JSON olmayan 404/502/503/504 cevabını "Servise şu an ulaşılamıyor" diye gösterir. `make seed` başlamadan gateway üzerinden servislerin hazır olmasını bekler. | – | S30. |

### 1.17 Aşama 15 – Uçtan uca testler ve CI

| # | Karar | Alternatif | Gerekçe |
|---|---|---|---|
| K143 | E2E iki katmanlı: **senaryolar API düzeyinde** (pytest + httpx, `tests/e2e`, 10 test), **arayüz için tek duman testi** (Playwright, üç rol aynı anda, üç ayrı tarayıcı bağlamı). | Hepsi Playwright ile | API testleri hızlı (~25 sn) ve kesin: saga sonucunu, ödeme durumunu, ticket'ı ve okuma modelini ayrı ayrı doğrular. Arayüz testi ekranların bu akışı gerçekten yürüttüğünü gösterir (kullanıcı kararı). |
| K144 | Test verisi **her koşuda üretilir**: benzersiz e-postalı restoran sahibi + restoran, müşteri, kurye. Profillerin ve restoran kopyalarının event'le oluşması beklenir. Seed'e bağımlılık yok. | Seed verisini kullanmak | Testler hem temiz (CI) hem kullanılan yığında çalışır, birbirini ve demo verisini bozmaz. Ölçüldü: aynı yığında 3 koşu art arda geçti. |
| K145 | **Kurye izolasyonu:** atama "en uzun boşta olan müsait kurye" olduğu için seed kuryeleri koşu boyunca molaya alınır. Kabul edilen her sipariş test içinde teslim edilerek kapatılır, testin kuryesi sonunda molaya alınır. Başka bir müsait kurye teslimatı alırsa test bunu adıyla söyleyerek düşer. | Kuryeyi rastgele kabul etmek | Yarım kalan teslimat sonradan müsait olan ilk kuryeye gider ve sonraki koşuyu bozar (S31). Belirsiz bekleme yerine net hata mesajı. |
| K146 | Eventual consistency için **`eventually()`**: koşul sağlanana kadar 0,3 sn arayla dener (varsayılan 30 sn), dolmazsa ne beklendiğini ve son durumu yazar. Sabit `sleep` yok. | Sabit bekleme süreleri | Hızlı makinede boşuna beklemez, yavaş CI'da erken düşmez. |
| K147 | **CI** (GitHub Actions) iki job'dur: `lint-test` (uv + npm, `make lint`, `make test`) ve onu bekleyen `e2e`. E2E job'ı `make env` ile rastgele şifreli `.env` üretir, `docker compose up --build --wait` ile yığını kurar, `make e2e-api` ve `make e2e-ui` koşar. Hata olursa compose logları ve Playwright raporu artifact olur; her durumda `down -v`. | E2E'yi CI dışında tutmak | Mikroservis hatalarının çoğu entegrasyonda çıkar. CI, temiz bir klonun tek komutla ayağa kalktığını da her push'ta kanıtlar (Aşama 16'nın ön koşulu). |

---

### 1.18 Ara aşama – Kod incelemesi: düzeltmeler ve servis içi katmanlar

Aşama 15'ten sonra kod ve mimari bir bütün olarak incelendi; bulunan hatalar Bölüm 2'de (S34–S39). Ödev kapsamına göre ayrıştırıldı: demoda ya da sunulan desenlerde görünen hatalar düzeltildi, üretim düzeyindeki eksikler §3.5'e iyileştirme önerisi olarak yazıldı.

| # | Karar | Alternatif | Gerekçe |
|---|---|---|---|
| K148 | **Compensation'lar "geri alınacak bir şey yoksa başarılı"dır.** `RejectTicket` ticket bulamazsa SUCCESS döner (`ReverseAuthorization` zaten böyleydi). | FAILURE dönmek | Komut zaman aşımında geri sarılırken asıl komut hiç uygulanmamış olabilir; compensation'ın başarısızlığı saga'yı FAILED yapar ve siparişi kalıcı olarak takar (S34). |
| K149 | Domain event topic'leri (`*.events`) **süresiz saklanır** (`retention.ms=-1`); komut, cevap ve DLQ topic'leri varsayılan sürede kalır. `create-topics.sh` ayarı var olan topic'lere de uygular. | Ayrı bir event store; projeksiyonu ayrı koleksiyonda kurup değiştirmek | Order History replay'i (K107) ve yeni açılan servislerin kopyalarını baştan kurması (S14) ancak tüm geçmiş Kafka'daysa doğrudur. Kafka burada basit bir event log'u görevi görür. Projeksiyonu kesintisiz değiştirmek iyileştirme önerisi (§3.5). |
| K150 | Sepet tarayıcıda **kullanıcıya özel anahtarda** (`cart:<userId>`) tutulur; oturumdaki kullanıcı değişince onun sepeti yüklenir. | Çıkışta sepeti silmek | Aynı tarayıcıda hesap değişince önceki kullanıcının sepeti görünmez (S35), kullanıcı da tekrar girdiğinde kendi sepetini bulur. |
| K151 | Serbest metin alanları (ad, adres, menü ürün adı) **kırpıldıktan sonra** doğrulanır (`StringConstraints(strip_whitespace=True, min_length=1)`). | Yalnızca arayüzde doğrulamak | Kural sunucuda olmalı; API doğrudan çağrılabilir (S37). |
| K152 | CI'ın e2e işinde, yığın ayağa kalktıktan sonra `make test-integration` çalışır. `REQUIRE_INFRA=1` iken altyapı isteyen testler **atlanmaz**, altyapıya ulaşılamazsa başarısız olur. | Testleri altyapısız iş içinde tutmak | İlk iş altyapısız olduğu için 247 testin 141'i atlanıyor ama CI yeşil görünüyordu (S39). |
| K153 | **Servis içi katmanlar standartlaştırıldı:** her serviste `api.py` (HTTP), `schemas.py` (istek/cevap modelleri + ORM→cevap dönüşümü) ve `service.py` (iş akışı ve transaction). `service.py` HTTP bilmez: `ServiceError` alt sınıfları (`NotFound`, `Conflict`, ...) ya da domain hataları fırlatır, `api.py` bunları status koduna çevirir. Davranış değişmedi (257 servis testi + 11 e2e testi değişmeden geçti). | Endpoint içinde iş mantığı (önceki hal); repository/DI katmanları | Endpoint'ler idempotency, fiyatlama, event, saga ve commit'i tek fonksiyonda yapıyordu. Repository ya da DI bu boyutta aşırı mühendislik olur; iki dosya yeterli. |
| K154 | Kafka handler'ları (`handlers.py`, `projections.py`) bu katmanlamaya **dahil edilmedi**: mesaj tarafının giriş noktalarıdır (adapter), transaction'ı chassis yönetir. | Handler'ları da `service.py` üzerinden çalıştırmak | Her handler zaten mesaj başına tek iş yapıyor; değişiklik riski kazancından büyük (kullanıcı kararı). |
| K155 | Küçük iş kuralları modele/domain'e taşındı: `Ticket.accept(ready_by)` (hazır olma saati ve kabul anı yalnızca ilk kabulde yazılır), restorana gösterilmeyen ticket durumları `HIDDEN_STATES` → `kitchen domain.py`, menü sıralaması `Restaurant.sorted_menu()`. | API'de bırakmak | Kural, kullanıldığı her yerde aynı kalsın. |

### 1.19 Aşama 16 – README, kaynak gösterimi ve temiz kurulum

| # | Karar | Alternatif | Gerekçe |
|---|---|---|---|
| K156 | Kod içi comment ve docstring'ler **İngilizce ve kısa**: kodun nedenini anlatanlar (eşzamanlılık, idempotency, saga kuralları) kaldı, kodu tekrar edenler silindi, rapora referanslar (Aşama N, K/S numaraları) çıkarıldı. Kullanıcıya görünen metinler Türkçe kaldı. Yalnızca comment değişti (Python dosyalarının AST'leri docstring hariç aynı). | Türkçe bırakmak | Kod, terimleri (saga, outbox, aggregate) zaten İngilizce; karışık dil okumayı zorlaştırıyordu. Rapor Türkçe olduğu için gerekçeler burada. |
| K157 | README **İngilizce** (kodla aynı dil); mimari özeti, temiz klondan hızlı başlangıç, servis içi dosya yapısı ve template'ten alınanlarla bizim yazdıklarımızın listesi eklendi. Template'in MIT lisans metni `THIRD_PARTY_NOTICES.md`'de. | Türkçe README; yalnızca bağlantı vermek | MIT, kopyalanan kısımlarla birlikte telif ve izin metninin verilmesini şart koşar. Ayrım K2/K3'te söz verildiği gibi açıkça görünür. |
| K158 | Frontend bağımlılıkları Makefile'da **ilk kullanımda kurulur**: `frontend/node_modules` hedefi `package-lock.json`'a bağlıdır (`npm ci`), `make test/lint/format/e2e-ui` buna bağlıdır; `e2e-ui` Playwright tarayıcısını da kurar. | README'de "önce npm ci" yazmak | Temiz klonda frontend hedefleri hata veriyordu (S40). Kilit dosyası değişince bağımlılıklar kendiliğinden yenilenir. |
| K159 | Temiz kurulum, repo geçici bir klasöre klonlanıp mevcut yığın volume'larıyla birlikte silinerek doğrulandı: `make up` → `make seed` → `make test` → `make e2e`. | Var olan klasörde denemek | Compose proje adı sabit (`fooddelivery`, Traefik bu ada göre filtreler); volume'lar silinmezse klon eski veriyi kullanır ve ilk kurulum sorunları görünmez. |

### 1.20 Aşama 16b – Restoranın reddi ve kuryenin teslimatı bırakması

Sistemde geri dönüş yolu yalnızca müşterinin iptaliydi: restoran siparişi reddedemiyor (cevap vermezse sipariş "Restoranın onayı bekleniyor"da kalıyordu), kurye de atanan teslimatı bırakamıyordu. İki işlev eklendi (kullanıcı kararı); Revise Order sagası ve kabul zaman aşımı iyileştirme önerisi olarak kaldı (§3.5).

| # | Karar | Alternatif | Gerekçe |
|---|---|---|---|
| K160 | Restoranın reddi Kitchen'da başlar (`POST /kitchen/tickets/{id}/decline`, sabit neden kodları: `OUT_OF_STOCK`, `TOO_BUSY`, `CLOSING`, `OTHER`): ticket `DECLINED` olur, `TicketDeclined` yayınlanır. Order bu event'le yeni **Decline Order Saga**'yı başlatır: sipariş `CANCEL_PENDING` → `ReverseAuthorization` → `CANCELLED` (`decline_reason`). | Reddi Order'a senkron çağrıyla bildirmek; ret için Order'da ayrı bir uç | Ticket'ın sahibi Kitchen; karar orada verilir, sonucu event'le yayılır (servisler arası senkron çağrı yok). Ödemenin geri alınması bir komut beklediği için saga çerçevesi (kalıcı durum, zaman aşımında yeniden gönderme) yeniden kullanıldı. Serbest metin yerine kod: arayüz Türkçe etiketi kendisi seçer. |
| K161 | Decline Order Saga'nın ilk adımının ileri yönü yoktur: siparişi kilitleyip nedeni yazan, sagayı başlatan handler'dır (Create Order Saga'nın 1. adımı gibi). Ticket zaten son durumda olduğu için hiçbir adım başarısız olamaz; compensation yok. | Sagaya parametre taşıyan bir bağlam eklemek | Çerçeve değişmeden kaldı; neden sipariş satırında (`decline_reason`) saklanır ve son adım onu `OrderCancelled` event'ine koyar. |
| K162 | **Müşterinin iptaliyle yarış:** müşterinin sagası ticket'a önce ulaştıysa (ticket `CANCEL_PENDING`, semantic lock) ret 409 alır. Ret önce geldiyse `BeginCancelTicket` / `ConfirmCancelTicket` `DECLINED` ticket için SUCCESS döner; müşterinin iptali tamamlanır, `TicketDeclined` Order'da atlanır (sipariş zaten iptal ediliyor). | Ret önce geldiyse müşterinin iptalini reddetmek | Her iki sırada da sonuç aynı ve tutarlı: sipariş `CANCELLED`, ödeme bir kez geri alınır (`ReverseAuthorization` idempotent). K148 ile aynı ilke: geri alınacak bir şey yoksa başarılı. |
| K163 | Order'da `kitchen.events` için **ayrı consumer group** (`order-kitchen-events`). `TicketDeclined`, `ApproveTicketReply`'dan önce gelirse (sipariş hâlâ `APPROVAL_PENDING`) handler geçici hata fırlatır ve mesaj beklemeyle yeniden denenir (`is_transient` genişletildi). | Event'i mevcut consumer'a eklemek; erken geleni atlamak | Mevcut consumer saga cevaplarını da okuyor; orada bekleyen bir mesaj `ApproveTicketReply`'ın işlenmesini engeller ve kilitlenme olurdu. Atlamak ise reddi kaybettirirdi. §3.5'teki "ayrı consumer group" önerisinin bir kısmı böylece uygulandı. |
| K164 | Kurye teslimatı **teslim almadan önce** bırakabilir (`POST /delivery/deliveries/{id}/release`): teslimat `WAITING_FOR_COURIER`'a döner, kurye **molaya geçer**, `CourierReleased` yayınlanır ve aynı transaction'da mevcut atama mantığıyla (advisory lock, en uzun boşta bekleyen kurye) başka kuryeye atanır. Teslim aldıktan sonra 409. | Kuryeyi müsait bırakmak | Müsait kalan kurye en uzun bekleyen olabilir ve teslimat ona geri atanırdı. Kurye ekranı bırakma sonrası kurye bilgisini (`CourierOut`) alır; teslimatın yeni sahibini göremez. |
| K165 | Order History'de `CourierReleased`, teslimat sırasını `$max` yerine **`$min`** ile "kurye bekleniyor"a indirir; sonraki `CourierAssigned` yeniden yükseltir. | Sırayı hiç geri almamak; event sayacı tutmak | Sıra numaraları geç gelen event'lere karşı yalnızca artıyordu (K106). Geri alma güvenli çünkü teslimat event'leri aynı topic ve anahtarla (orderId) sıralı gelir: bırakma, sonraki atamadan önce işlenir. |
| K166 | Arayüzde ret nedeni ve bırakma onayı kart içinde açılan düğmelerle sorulur (dialog yok); restoran geçmişinde ret nedeni, müşteri detayında "Restoran reddetti: … Ödeme yetkisi iade edildi." görünür. | Modal dialog | Daha az bileşen, test etmesi kolay; mevcut ekranlarla aynı görünüm. |


### 1.21 Aşama 17 – UML diyagramları

Rapor ve video için 20 diyagram çizildi: use case, analiz domain modeli, servis bazında tasarım sınıf diyagramları, ortak kütüphane (chassis), dört durum makinesi, beş sequence, bileşen ve deployment. Kaynaklar `docs/uml/*.puml`, çıktılar `docs/uml/png/` (`make uml`).

| # | Karar | Alternatif | Gerekçe |
|---|---|---|---|
| K167 | Diyagramlar **PlantUML** ile, **Docker** imajıyla (`plantuml/plantuml:1.2025.10`, sürüm sabit) üretilir: `make uml`. | Mermaid; draw.io gibi elle çizim; yerel PlantUML jar + Graphviz | Metin tabanlı kaynak git'te diff'lenir ve kodla birlikte güncellenir. Docker imajı Graphviz'i içerdiği için kurulum gerekmez; sürüm sabit olduğu için çıktı her makinede aynıdır. Mermaid Word'e doğrudan girmez ve sınıf/deployment diyagramlarında sınırlı. |
| K168 | Diyagram metinleri **tamamen İngilizce**, adlar koddaki gibi (`Order.begin_decline`, `TicketDeclined`, `CANCEL_PENDING`). | Türkçe ya da karışık | Diyagram ile kod birebir eşleşir; okuyucu bir adı kodda aratabilir. Rapor metni Türkçe kalır. |
| K169 | Tasarım modeli **servis başına bir sınıf diyagramı** (küçük olan restaurant/consumer/auth tek diyagramda); her biri aggregate, alanlar, durum enum'u, servis fonksiyonları ve replica tablolarını gösterir. | Tüm servisleri içeren tek büyük diyagram | Database per service gereği servisler arasında sınıf ilişkisi yoktur; tek diyagram A4'te okunmaz. Servisler arası ilişki bileşen diyagramında ve sequence'larda gösterilir. |
| K170 | `docs/` içindeki Mermaid blokları kaldırıldı, yerine PNG'ler bağlandı. | İkisini birlikte tutmak | Tek kaynak: aynı diyagramın iki kopyası zamanla birbirinden kopar (örn. 16b'deki yeni durumlar). |
| K171 | Ortak görünüm `docs/uml/style.iuml` (font DejaVu Sans, 150 dpi, gölgesiz, açık renkler) her diyagrama `!include` edilir. | Diyagram başına ayar | Rapor sayfalarında tutarlı görünüm; 150 dpi Word'de A4 genişliğinde net basılır. |
| K172 | Bileşen diyagramında servisler tek paket olarak gösterilir; rotalar oklar yerine notta yazılır. | Her servisten Postgres/Kafka'ya ayrı ok | İlk çizimde 8 servis × (Traefik, Kafka, Postgres) okları okunmaz hâle geldi; ayrıntı zaten servis tablosunda ve sequence'larda var. |


### 1.22 Aşama 18–19 – Word raporu

Ödevin istediği proje raporu yazıldı: `report/BLM5126_Proje_Raporu.docx` (ve PDF'i), 20 sayfa, 11 şekil, 13 tablo. Bölümler ödevin maddelerini izler: konu tanımı, gereksinimler (hikâyeler, senaryolar, işlevsel olmayan gereksinimler), analiz modeli, tasarım modeli, mimari tasarım, değerlendirme ve iyileştirme önerileri.

| # | Karar | Alternatif | Gerekçe |
|---|---|---|---|
| K173 | Rapor **kısa** tutuldu (~20 sayfa); 172 karar ve 46 sorunun yalnızca en önemlileri metinde, tam liste için bu dosyaya atıf. | Bütün tabloların ekte verilmesi | Kullanıcının tercihi. Hoca raporu okuyabilir; ayrıntı `docs/`, kod ve bu günlükte. |
| K174 | Rapora 20 diyagramdan 11'i girdi (use case, domain, Order ve Delivery tasarımı, dört durum makinesi, outbox, Create ve Decline sequence, bileşen, deployment); diğerleri `docs/uml/png/` dosya adıyla anılır. | Hepsini koymak | Sayfa sınırı; seçilenler ödevin her maddesini karşılıyor. |
| K175 | Kapakta ad, öğrenci no, ders sorumlusu ve kaynak kod bağlantısı **yer tutucu** (`[Ad Soyad]` vb.); Word'de doldurulacak. | Bilgileri rapora gömmek | Kullanıcının tercihi; kişisel bilgiler koda girmedi. |
| K176 | Rapor `report/generator/` altındaki docx-js betiğiyle üretilir (`build.js`); PDF, LibreOffice'le içindekiler tablosu güncellenerek alınır (`topdf.py`). | Elle Word'de yazmak | Diyagram ya da metin değişince rapor yeniden üretilebilir. Yer tutucular doldurulduktan sonraki düzenlemeler Word'de yapılmalı (betik yeniden çalışırsa üzerine yazar). |

### 1.23 Aşama 20 – Video senaryosu

En fazla 5 dakikalık videonun senaryosu yazıldı: `report/video_senaryosu.md`. Dosyada kayıt öncesi hazırlık, dokuz sahne, her sahnenin anlatım metni ve tıklanacak adımlar var. Senaryo Playwright ile arayüz üzerinden baştan sona prova edildi; bütün sahneler geçti ve aksiyonlar kesintisiz 66 sn sürdü.

| # | Karar | Alternatif | Gerekçe |
|---|---|---|---|
| K177 | Video, ekran kaydı ve canlı Türkçe anlatım olarak çekilir: önce component diyagramı üzerinden mimari, sonra canlı demo. | Slayt ve ayrı demo; yalnız demo | Kullanıcının tercihi. Ödev hem mimarinin anlatılmasını hem sistemin çalışırken gösterilmesini istiyor. |
| K178 | Demo üç rol yan yana (müşteri, restoran, kurye pencereleri) yapılır; Zeynep molaya alınır, teslimatlar Ali'ye gider. | Rolleri sırayla göstermek | Saga ve olayların etkisi tek bakışta görülür; atanacak kurye önceden bellidir. |
| K179 | Gösterilen senaryolar: mutlu yol, kart reddi (telafi), iptal (semantik kilit), restoranın reddi, accounting kapalıyken sipariş (dayanıklılık), Jaeger ve Grafana. Kurye bırakma, DLQ, ölçekleme ve 429 videoya girmedi. | §3.6'daki her maddeyi göstermek | 5 dakika sınırı; seçilenler sagaları, asenkron iletişimi ve gözlemlenebilirliği kapsıyor. Diğerleri raporda anlatılıyor. |
| K180 | Kayıttan önce `make clean && make up && make seed` ile temiz veri kullanılır. | Mevcut veriyle çekmek | Provalardan kalan siparişler müşteri geçmişinde görünmesin. |

---

## 2. Karşılaşılan sorunlar ve çözümleri

| # | Aşama | Sorun | Çözüm |
|---|---|---|---|
| S1 | 0 | Order History'de event'ler farklı topic'lerden geldiği için sıraları karışabilir. Örneğin `CourierAssigned`, `TicketPreparationStarted`'dan önce gelebilir; "son gelen event'e göre durum" yaklaşımı geri gidebilir. | Sipariş, ticket ve teslimat durumları ayrı alanlarda tutulur. Gösterilen durum ulaşılan en ileri aşamaya göre hesaplanır. Kurye bilgisi ana durumdan ayrıldı. |
| S2 | 1 | Host'ta 8000 ve 3000 portları başka projelerin container'larınca kullanılıyordu. | Kullanıcının isteğiyle o iki container durduruldu (silinmedi). |
| S3 | 1 | Sınırlı RAM (~3 GB boş). | Tek Postgres sunucusu (K29), Kafka heap sınırı, container bellek limitleri, Mongo cache 0.25 GB. Sonuç: altyapı ~1 GB. |
| S4 | 1 | Jaeger ve Kafka UI imajlarında healthcheck yapacak araç (shell/curl) yok. | Bu ikisine healthcheck eklenmedi; arayüzlerinin açıldığı elle doğrulandı. |
| S5 | 2 | Makinedeki eski uv (0.8.13), kararlı Python 3.14'ü tanımadığı için 3.14.0rc2'yi kurdu. Pydantic bu ön sürümde çalışmadı (`_eval_type` hatası). | Yerelde ve Docker'da Python 3.13'e geçildi. |
| S6 | 2 | Kök proje workspace üyelerine bağlı olmadığı için `uv sync` ortak kütüphaneyi kurmadı. | Kök `pyproject.toml` tüm üyeleri bağımlılık olarak listeler. |
| S7 | 2 | `--no-access-log` verildiği halde istek logları ikileniyordu. Bizim log ayarımız uvicorn'un kapattığı access logger'ı yeniden açıyordu. | `uvicorn.access` logger'ı kapatıldı; istek logunu tek noktadan middleware yazar. |
| S8 | 2 | Docker imajına ortak kütüphanenin **eski sürümü** giriyordu. uv, yerel paketleri sadece `pyproject.toml` değişince yeniden derliyordu. | Her pakete `cache-keys = [pyproject.toml, src/**/*.py]` eklendi. |
| S9 | 3 | Proje adının değişmesiyle compose proje adı, network ve Kafka cluster id'si değişti; eski volume'lar yeni cluster id ile uyumsuz kalacaktı. | Eski stack volume'larıyla kapatıldı ve sıfırdan kuruldu. Cluster id, Kafka'nın beklediği 22 karakterlik biçime getirildi (`fooddelivery-kraft-001`). |
| S10 | 4 | Makine yeniden başladıktan sonra auth sürekli yeniden başlıyordu: auth'ta `restart: unless-stopped` vardı ama Postgres/Kafka'da yoktu; Docker yalnızca auth'u başlattı, DB adresi çözülemedi. | Tüm uzun ömürlü altyapı container'larına aynı restart politikası eklendi (K67). |
| S11 | 4 | Tarayıcıda süresi dolmuş token kalırsa, onu taşıyan her istek (login dahil) gateway'de 401 alır. | Doğru davranış (bozuk token anonim sayılmamalı). Frontend (Aşama 13) 401 alınca token'ı silecek, login isteğine token eklemeyecek. |
| S12 | 5 | Testler bir hata yakaladı: yeni oluşturulan ya da düzenlenen menü, isme göre değil ekleme sırasına göre dönüyordu ve fiyatlar girildiği gibi (`25`, `25.00` yerine) çıkıyordu. Nesneler flush'tan sonra DB'den yeniden okunmadığı için ilişkinin `order_by` ayarı ve `NUMERIC(10,2)` yuvarlaması uygulanmıyordu. Sonuç olarak aynı restoranın cache'teki ve DB'deki hali farklı olabilirdi. | Fiyat girişte 2 haneye yuvarlanır; menü çıktıda ve event'te her zaman isme göre sıralanır. |
| S13 | 6 | Aynı `Idempotency-Key` ile eşzamanlı iki istekte unique ihlali `commit`'te değil, satırın yazıldığı `flush`'ta oluşur (ikinci transaction, ilki commit edilene kadar unique index'te bekler, sonra hata alır). Hata yalnızca commit etrafında yakalansaydı ikinci istek 500 dönerdi. | `try` bloğu flush + outbox + commit'i birlikte kapsar; hata gelirse rollback yapılır ve kazanan sipariş 200 ile döner. 5 eşzamanlı istekle test edildi (tek sipariş, tek event). |
| S14 | 7 | Yeni açılan Kitchen servisi, tüm `RestaurantCreated` geçmişini Kafka'dan (`earliest`) okuyarak sahiplik kopyasını kendisi kurdu; önceden açılmış restoranlar için ek işlem gerekmedi. Ancak Kafka'nın saklama süresi dolarsa yeni bir servis eski event'leri göremez. | Event topic'leri artık süresiz saklanıyor (K149); yeni servis tüm geçmişi okuyabilir. |
| S15 | 8 | Order servisi `order.saga-replies`'ı baştan okuyunca, Aşama 5 ve 7'deki elle denemelerden kalan ve hiçbir saga'ya ait olmayan 6 cevap geldi. | Beklenen davranış: saga tablosunda olmayan cevaplar loglanıp atlandı (K93). Temiz kurulumda bu durum olmaz. |
| S16 | 9 | Planlanan `FOR UPDATE SKIP LOCKED` ile kurye müsait olurken aynı anda gelen teslimat **atanmadan kalabiliyordu** (kurye boşta, teslimat bekliyor). Yarış testi kilitsiz sürümde 50 denemede 2 kez bu hatayı yakaladı. | Tüm atamalar tek bir transaction-düzeyi advisory lock'la sıraya sokuldu (K101). Aynı test kilitle 50/50 geçti; test kalıcı olarak 20 denemeyle çalışıyor. |
| S17 | 9 | Delivery ilk açılışta `kitchen.events`'i baştan okudu ve önceki elle denemelerden kalan kabul edilmiş ticket'lar için teslimat açtı; yeni kayıt olan kurye en eski bekleyeni (FIFO) aldı. Bir denemede sipariş, Order'ın menü kopyası henüz güncellenmeden verildiği için 404 aldı (K80). | Beklenen davranış. Elle deneme betiği eski test kuryelerini önce "müsait değil" yaptı, sipariş isteğini restoran kopyaya ulaşana kadar tekrarladı. Temiz kurulumda geçmiş veri olmaz. |
| S18 | 10 | Ortak Dockerfile her servisten `alembic.ini` ve `alembic/` kopyalıyordu; Alembic'i olmayan Order History'nin imajı kurulamazdı. Ayrıca servis dizini `order-history` olursa Python modül adı (`order-history_service`) geçersiz olurdu. | Migration dosyaları bind-mount ile yalnızca varsa kopyalanır. Dizin `services/order_history`, compose'daki servis adı `order-history`. |
| S19 | 10 | Elle denemede "Restoran kabul etti" anında kurye alanı boştu, birkaç yüz ms sonra doldu. | Beklenen: kitchen.events ve delivery.events ayrı topic'ler, okuma modeli sonunda tutarlı (eventual consistency). Raporda CQRS ödünleşimi olarak anlatılacak. |
| S20 | 11 | İzleme açılınca Order, Kitchen ve diğer servisler başlamadı: chassis pymongo enstrümantasyonunu içe aktarıyordu, ama pymongo yalnızca Order History'nin imajında kurulu. | Redis/pymongo enstrümantasyonu yalnızca kütüphane kuruluysa (`importlib.util.find_spec`) yüklenir. |
| S21 | 11 | HTTP metriklerinde route etiketi hep `unmatched` çıktı. FastAPI 0.168, `include_router` ile eklenen route'ları iç içe tutuyor; `scope["route"].path` öneksiz (`/items/{id}`) geliyor. | Route şablonu OpenTelemetry'nin kendi çözücüsüyle bulunur. Metrik etiketi ile span adı aynı olur (`/api/orders/{order_id}`). Testle doğrulandı. |
| S22 | 11 | SQLAlchemy enstrümantasyonu `create_async_engine`'i sarmalıyor, ama chassis bu fonksiyonu modül yüklenirken adıyla içe aktardığı için sarmalama etkisiz kalacaktı. | Engine, oluşturulduktan sonra açıkça enstrümante edilir (`instrument_engine`). |
| S23 | 11 | Jaeger trace'leri bellekte tutuyor; Jaeger yeniden başlayınca eski trace'ler kayboldu. Elle denemede yine önceki koşunun boşta kalan kuryesi teslimatı aldı (S17 ile aynı). | Demo için yeterli. Kalıcı depolama (Badger/Elasticsearch) iyileştirme önerisi. Deneme betiği kurye listesini her koşudan önce auth DB'den yeniler. |
| S24 | 12 | Accounting kapalıyken verilen sipariş 30 sn'de reddedilmedi, beklemede kaldı. | Doğru davranış: `AuthorizeCard` zaman aşımında geri sarma `ReverseAuthorization` ile başlar, bu da accounting'i bekler (30 sn'de bir yeniden gönderilir). Kart iadesi kesinleşmeden sipariş "Reddedildi" gösterilmez. Uzak compensation'ı olmayan adımda (consumer kapalı) sipariş 31,5 sn'de REJECTED oldu. |
| S25 | 12 | Sipariş akarken bir order kopyası durdurulunca bazı istekler 15 sn askıda kaldı, biri 504 döndü. Kopya kapanınca IP'si ağdan kalkıyor: bağlantı reddedilmiyor, cevapsız kalıyor. Traefik varsayılan 30 sn bağlantı süresi doluncaya kadar bekliyor, retry hiç devreye girmiyordu. | Bağlantı süresi 1 sn, retry 4 deneme ve 2 sn aralıklı aktif health check (K127). 3 koşuda 0 hata. |
| S26 | 12 | Traefik loglarında başka bir projenin router'ları için hata (`https-redirect@docker does not exist`) çıkıyordu: Docker provider makinedeki bütün container'ları görüyordu. | Provider'a compose proje adı kısıtı eklendi (K128). |
| S27 | 12 | Postgres yeniden başlarken `GET /api/orders/{id}` birkaç kez 500 döndü. | Mesaj tarafı doğru çalıştı (geçici hata → bekleme, sipariş tamamlandı). HTTP tarafında DB yokken 500 yerine 503 + `Retry-After` dönmek iyileştirme önerisi. |
| S28 | 13 | `npm install` "Cannot read properties of null (reading 'edgesOut')" ile çöktü. npm 10.9'un bağımlılık ağacı hatası; gerçek bir sürüm çakışması yok. | `.npmrc`'ye `legacy-peer-deps=true`; Docker build'de de aynı dosya kullanılıyor. |
| S29 | 13 | Kurye satırı "Kurye: Kurye: Zeynep" görünüyordu: Order History `courier` alanını zaten etiketli metin olarak veriyor. | Arayüz alanı olduğu gibi gösteriyor (etiket tek yerde, okuma modelinde). |
| S30 | 14 | `make up` sonrası hemen çalışan `make seed` çöktü. Sebep: servis yeniden başlarken Traefik o servisin router'ını kaldırıyor, `/api/auth/...` istekleri Aşama 13'te eklenen `PathPrefix(/)` router'ına düşüp nginx'ten **405 HTML** alıyordu. Servis kesintisinde istemciye yanıltıcı cevap. | Frontend router'ından `/api` dışlandı (artık gateway 404 döner), arayüz bu cevabı "servise ulaşılamıyor" diye gösterir, seed gateway'i bekler (K142). Auth yeniden başlatılarak doğrulandı: kesinti boyunca 404, sonra 422 (normal doğrulama hatası). |
| S31 | 15 | Arayüz testi, API testlerinden kalan bir teslimatı aldı ("Teslim aldım" beklenmedik şekilde aktifti). Geç iptal ve iptal–kabul yarışı testlerinde restoran siparişi kabul ediyor, bu da teslimat planlıyordu; teslimat hiç tamamlanmadığı için sonradan müsait olan ilk kuryeye atandı. | Kabul edilen her sipariş test içinde teslim edilerek kapatılıyor (`finish_delivery`). Arayüz testi teslimatın kendi restoranına ait olduğunu kontrol ediyor (K145). |
| S32 | 15 | Arayüz testinin kuryesi test sonunda müsait kalınca sonraki API koşusunda teslimatı o aldı. API testi "teslimat 'UI Kurye …' kuryesine gitti" mesajıyla düştü. | Her iki e2e katmanı da kendi kuryesini sonunda molaya alıyor. |
| S33 | 15 | `pyproject.toml`'daki `--import-mode=importlib` test dizinini `sys.path`'e eklemediği için e2e yardımcı modülü import edilemedi. | Yardımcılar `tests/e2e/support.py`'de; `make e2e-api` pytest'i `--import-mode=prepend` ile çalıştırıyor. Unit testlerin ayarı değişmedi. |
| S34 | İnceleme | `CreateTicket` zaman aşımına uğrayıp geri sarılırken ticket hiç açılmamışsa (FAILURE dönmüş ya da DLQ'ya düşmüş) `RejectTicket` FAILURE dönüyordu; compensation başarısız sayıldığı için saga FAILED oluyor, sipariş APPROVAL_PENDING'de kalıyordu. | K148. Test: ticket'sız `RejectTicket` → SUCCESS. |
| S35 | İnceleme | Sepet tek bir localStorage anahtarındaydı, çıkışta silinmiyordu: aynı tarayıcıda başka hesapla girilince önceki kullanıcının sepeti görünüyordu. | K150. Saklama mantığı `cartStorage.ts`'e ayrıldı, 4 test. |
| S36 | İnceleme | Auth kaydı ve restoran oluşturmada `flush()` try bloğunun dışındaydı: aynı e-posta/sahiple eşzamanlı iki istekte ikincisi 409 yerine 500 alıyordu (S13'teki tuzağın aynısı; Order'da doğru yapılmıştı). | Flush + outbox + commit birlikte try içinde, hatada rollback. Eşzamanlı iki istekle test; testler eski kodda `IntegrityError` ile düştü. |
| S37 | İnceleme | Yalnızca boşluktan oluşan teslimat adresi (`"   "`) API'de kabul ediliyor, boş adresli sipariş oluşuyordu (arayüz engelliyordu). | K151. |
| S38 | İnceleme | Delivery'de `TicketAccepted`, `RestaurantCreated`'dan önce işlenirse teslimatın restoran adı ve alım adresi boş kalıyordu (aynı durum `OrderCreated` için ele alınmıştı). | `RestaurantCreated` gelince o restoranın eksik teslimatları doldurulur. Test eklendi. |
| S39 | İnceleme | CI'ın ilk işi altyapısız; altyapı isteyen 141 test sessizce atlanıyordu. E2E işi altyapıyı kuruyor ama bu testleri çalıştırmıyordu. | K152. Doğrulandı: altyapı yokken `REQUIRE_INFRA=1` ile testler hata verir, bayraksız atlanır. |
| S40 | 16 | Temiz klonda `make e2e-ui` (ve `make test`, `make lint`) `ERR_MODULE_NOT_FOUND` ile düştü: `frontend/node_modules` yoktu, CI'da ise ayrı bir `npm ci` adımı olduğu için fark edilmemişti. | K158. Doğrulandı: klonda `node_modules` silinip `make lint` ilk seferde `npm ci` çalıştırdı, ikinci seferde çalıştırmadı. |
| S41 | 16 | Klon testinden sonra yığın ana klasörden kaldırılınca bütün servisler `password authentication failed` ile yeniden başladı: volume'lar klonun `.env` şifreleriyle kurulmuştu. Postgres ve Mongo kullanıcıları yalnızca ilk açılışta oluşturulur; `.env` silinip yeniden üretilirse aynı durum oluşur. | `make clean && make up`. README'nin "Troubleshooting" bölümüne yazıldı. Şifreleri her açılışta güncellemek iyileştirme önerisi olarak bırakıldı. |
| S42 | 16b | Yeni Playwright testi tek başına geçerken tüm paketle birlikte çalışınca kurye girişinde `/login` sayfasında kaldı. Gateway'deki giriş sınırı (dakikada 10, `fd-login-ratelimit`) aşılıyordu: her `setupWorld` yaklaşık 5 API girişi yapıyor, arayüz girişleri de bunlara ekleniyor. API yardımcısı 429'da bekliyordu, arayüz formu ise beklemiyordu. | `signIn` `e2e/setup.ts`'e taşındı; iki spec de bunu kullanıyor. Giriş yanıtı 429 olursa `Retry-After` kadar bekleyip formu yeniden gönderiyor. Doğrulandı: arayüz paketi üç kez üst üste 3/3 geçti. |
| S43 | 17 | `Order` tasarım diyagramında "Restaurant replica (from restaurant.events)" paketi iç içe iki pakete bölündü ("events)" adlı boş bir paket çıktı). PlantUML paket adındaki noktayı ad alanı ayırıcısı sayıyor. | Ortak stil dosyasına `set separator none` eklendi. |
| S44 | 17 | Accounting diyagramında `order_id: str (PK)` alanı metotlar bölümüne düştü: PlantUML parantez içeren satırı metot sanıyor. | Parantezli alan satırlarına `{field}` öneki eklendi (Delivery, Kitchen, Order History, chassis). |
| S45 | 17 | Diyagramları kodla karşılaştırırken `docs/services.md` işbirlikleri tablosunda Order'ın `TicketDeclined`'ı dinlediğinin yazmadığı görüldü (16b'de atlanmış). | Satır güncellendi: "`TicketDeclined` (Decline Order Saga, ayrı consumer group)". |
| S46 | 17 | Outbox/consumer sequence'ında hata dalı (yeniden deneme / DLQ) offset commit'inden sonra çizilmişti; kodda (`_run`) commit, işleme bittikten sonra yapılır. | Sıra düzeltildi: işle → (gerekirse DLQ ya da bekle) → offset commit. |
| S47 | 18–19 | İlk sürüm 24 sayfaydı; büyük diyagramların önünde ve bölüm sonlarında boş alanlar vardı. | Kitchen tasarımı ve Cancel sequence'ı metinde dosya adıyla anıldı; diyagramlar küçültüldü; bölümler (1. hariç) yeni sayfadan başlamıyor. Sonuç 20 sayfa. Başlıklarda "sonrakiyle birlikte tut" kapatılınca boşluk kapanıyor ama sayfa sonunda yalnız başlık kalıyordu; açık bırakıldı. |
| S48 | 18–19 | LibreOffice'le alınan PDF'te içindekiler tablosunda sayfa numaraları yoktu (alanlar Word'de açılışta güncelleniyor, LibreOffice'te güncellenmiyor). | `topdf.py`: belge LibreOffice'te (UNO) açılır, dizinler ve alanlar güncellenir, sonra PDF alınır. |
| S49 | 20 | Video provasında accounting durdurulup `docker compose start accounting` ile açılınca sipariş "Reddedildi (SAGA_TIMEOUT)" oldu: Compose bağımlılık olan `kafka-init`'i yeniden çalıştırdığı için servis ~35 sn sonra geldi ve 30 sn'lik saga zaman aşımı doldu. | Servis `docker compose up -d --no-deps accounting` ile açılıyor (~5 sn); kesinti 15 sn'nin altında tutulunca sipariş ~20 sn'de onaylandı. Senaryoya uyarı olarak yazıldı. Davranış doğru (S24); sorun yalnızca demo komutundaydı. |

**Bilinen küçük eksikler**
- Container açılırken Alembic'in 2 satırlık logu JSON değil, düz metin olarak çıkıyor (uygulama başlamadan önce yazılıyor).
- Outbox sırası satır id'sine göredir. İki ayrı transaction **aynı aggregate** için eşzamanlı yazarsa commit sırası ile id sırası farklı olabilir. Pratikte aggregate satırı güncellenirken kilitlendiği için bu durum oluşmaz; raporda sınır olarak belirtilecek.
- DLQ'daki mesajları yeniden işleme elle yapılır; bunun için bir araç yok.
- Seed betiği, Order'ın restoran kopyasının güncellendiğini beklemez (Order'da kopya için okuma ucu yok). Seed'den hemen sonra (<1 sn) verilen sipariş 404 alabilir (K80).

---

## 3. Rapora eklenecekler
Ödevin istediği bölümlere göre düzenlenmiştir.

### 3.1 Konu tanımı, senaryolar, işlevsel olmayan gereksinimler
- Kaynak: `docs/requirements.md`. İçinde konu tanımı, 3 aktör, 14 kullanıcı hikâyesi, 10 Given/When/Then senaryosu ve 8 işlevsel olmayan gereksinim var.
- Her işlevsel olmayan gereksinim için "nasıl karşılanır" sütunu var; raporda gerçekleşen çözümlerle güncellenecek.

### 3.2 Analiz modeli
- Kaynak: `docs/domain.md`: analiz domain modeli (isimlerden sınıflar), sistem operasyonları (fiillerden komutlar ve sorgular), kritik operasyonların ön ve son koşulları.
- Kitabın Böl. 2.1'deki 3 adımlı yöntemi anlatılacak: sistem operasyonlarını bul → servisleri belirle → servis API'lerini ve işbirliklerini belirle.
- Diyagramlar (hazır, Aşama 17): `docs/uml/png/use-case.png`, `analysis-domain.png`.

### 3.3 Tasarım modeli
- Kaynak: `docs/messaging.md`: Order, Ticket ve Delivery durum makineleri, saga adımları.
- Diyagramlar (hazır, Aşama 17, `docs/uml/png/`): sınıf: `design-order`, `design-kitchen`, `design-accounting`, `design-delivery`, `design-restaurant-consumer`, `design-order-history`, `chassis`; durum makineleri: `state-order`, `state-ticket`, `state-delivery`, `state-payment`; sequence: `seq-create-order`, `seq-cancel-order`, `seq-decline-order`, `seq-courier-release`, `seq-outbox-consumer`.
- Anlatılacak kitap kavramları: aggregate, domain event, semantic lock, compensatable/pivot/retriable işlemler.
- Mesajlaşma altyapısı (Aşama 3): mesaj zarfı yapısı (tablo), outbox → polling publisher → Kafka → idempotent consumer akışı için bir sequence diyagramı, lider seçimi (advisory lock) için kısa açıklama. Kaynak: `libs/common/src/fd_common/messaging/`.
- Teslim garantisi tartışması: at-least-once + idempotent consumer = etkin olarak exactly-once (K52, K53).
- Saga katılımcısı olarak Consumer (Aşama 5): `VerifyConsumer` komutu → `VerifyConsumerReply` (SUCCESS / FAILURE + reason), saga_id korunur. Kaynak: `services/consumer/src/consumer_service/handlers.py`.
- Restaurant aggregate'i (Restaurant + MenuItem) ve tam menü değiştirme kuralları (K72).
- Order aggregate'i (Order + OrderLineItem), durum makinesi ve geçiş tablosu (K78); sipariş kuralları (K79); menü kopyası (K80). Kaynak: `services/order/src/order_service/domain.py`, `models.py`.
- Idempotency-Key akışı (K81): bir sequence diyagramı (ilk istek 201, tekrar 200) eklenebilir.
- Ticket aggregate'i ve durum makinesi (K84–K89), saga komutlarının cevap tablosu (docs/messaging.md). Kaynak: `services/kitchen/src/kitchen_service/`.
- Accounting: yetkilendirme simülasyonu, kalıcı karar ve retriable geri alma (K86, K88). Kaynak: `services/accounting/src/accounting_service/`.
- Semantic lock'un DB seviyesinde nasıl sağlandığı (K87): kabul ile iptalin yarışı için bir sequence diyagramı.
- Saga çerçevesi (K91–K94): adım tanımı, `saga_instances` tablosu, ileri/geri yürütme için bir aktivite ya da durum diyagramı. Kaynak: `services/order/src/order_service/saga/`. Create Order ve Cancel Order sequence diyagramları gerçek mesaj adlarıyla çizilecek (`docs/messaging.md` §3–4).
- Gerçek ortamda ölçülen saga süresi: bir sipariş ~1,9 sn'de APPROVED oluyor (4 komut-cevap turu; her mesaj outbox'tan 0,5 sn aralıkla okunuyor).
- Delivery (Aşama 9): teslimat durum makinesi, kurye atama akışı (iki tetikleyici) ve advisory lock gerekçesi (K100–K101, S16) için bir sequence diyagramı. Kaynak: `services/delivery/src/delivery_service/`.
- Order History / CQRS (Aşama 10): okuma modeli dokümanının yapısı (alanlar, sıra numaraları, `applied`, timeline), event → alan eşleme tablosu (`status.py`), idempotent atomik güncelleme (K105) ve replay akışı (K107) için birer diyagram. Kaynak: `services/order_history/`.
- Gözlemlenebilirlik (Aşama 11): bir siparişin Jaeger'daki trace'inin ekran görüntüsü (traefik → auth → order → saga turları → order-history), trace bağlamının outbox → Kafka header → consumer yolculuğu için bir sequence diyagramı (K111–K112), Grafana panosunun ekran görüntüsü. Kaynak: `libs/common/src/fd_common/tracing.py`, `metrics.py`, `docs/messaging.md` §8.
- Dayanıklılık (Aşama 12): consumer'ın hata akışı (geçici → bekle, kalıcı → DLQ) için bir aktivite diyagramı; saga zaman aşımı için sequence diyagramı (accounting kapalı → ReverseAuthorization bekler → accounting gelir → AUTHORIZED → REVERSED → REJECTED); `Step.on_timeout` tablosu (`docs/messaging.md` §3). Kaynak: `fd_common/messaging/consumer.py`, `order_service/saga/timeouts.py`.
- Kimlik (Aşama 4): `User` modeli, JWT içeriği (`sub`, `role`, `exp`), `fd_common.security` (`get_current_user`, `require_roles`). Kaynak: `services/auth/`, `libs/common/src/fd_common/security.py`.

### 3.4 Mimari tasarım
- Kaynak: `docs/services.md`: servis listesi, sahip olunan veri, API'ler, işbirlikleri, altyapı bileşenleri.
- Diyagramlar (hazır, Aşama 17): `docs/uml/png/component.png` (servisler + Kafka + DB'ler + gateway + gözlemlenebilirlik), `deployment.png` (Docker Compose, network, volume'lar, portlar).
- **Kullanılan desenler tablosu** (kitap sayfalarıyla): Microservice architecture, Decompose by business capability, API gateway, Access token, Server-side discovery / 3rd party registration, Messaging, Transactional outbox + polling publisher, Idempotent consumer, Saga (orkestrasyon), Semantic lock, CQRS, Database per service, Microservice chassis, Externalized configuration, Health check API, Log aggregation (JSON log), Distributed tracing, Application metrics, Dead letter channel, Retry / Rate limiting (gateway), Deploy a service as a container.
- **Cache-aside (Redis):** okuma ve geçersiz kılma akışı (K74–K75), Redis düşükken davranış. Bir sequence diyagramı eklenebilir.
- **Güvenlik akışı (Access token deseni, s. 354):** istemci → Traefik → ForwardAuth (`/api/auth/verify`) → token geçerliyse `X-User-Id`/`X-User-Role` eklenir → servis rolü kontrol eder. Bunun için bir sequence diyagramı çizilecek; "yumuşak" doğrulama ve header sahteciliğine karşı koruma (K59) anlatılacak.
- **Servis içi katmanlar (K153–K154):** her serviste aynı dosya yapısı: `api.py` (HTTP) → `service.py` (iş akışı, transaction) → `domain.py` / `models.py` (kurallar, aggregate); `schemas.py` istek/cevap modelleri; `handlers.py` mesaj tarafının giriş noktası. Bir servis (ör. Order) için katman diyagramı ve "createOrder isteği katmanlardan nasıl geçer" anlatımı eklenecek.
- **Teknoloji seçimleri ve gerekçeleri:** Bölüm 1'deki K tablosu özetlenecek.
- **Hocanın örneğiyle karşılaştırma** (`microservices-sample`): Zuul ↔ Traefik, Consul ↔ Docker discovery, RabbitMQ ↔ Kafka, Mongo+MySQL ↔ Postgres+Mongo+Redis, ELK ↔ JSON log + Jaeger + Prometheus/Grafana.
- **Template kullanımı:** `full-stack-fastapi-template`'ten alınanlar (config yapısı, Alembic, uv'li Dockerfile adımları, prestart mantığı, React arayüz) ve bizim yazdıklarımız açıkça ayrılacak. Arayüzde template'ten gelen: Vite/TS/Biome ayarları, `components/ui` (shadcn), sidebar, AuthLayout, tema, toast. Bizim yazdıklarımız: `src/api/` istemcisi, sepet (`features/cart`), rol yönlendirmesi, bütün müşteri sayfaları, nginx + Dockerfile (K131).
- **Arayüz ↔ arka uç:** aynı origin + gateway (K132), polling ve okuma modelinin gecikmesinin arayüzde ele alınması (K136), Idempotency-Key (K135). Ekran görüntüleri: restoran listesi, sepet (minimum uyarısı), sipariş detayı + zaman çizelgesi, reddedilen sipariş.

### 3.5 Değerlendirme, tartışma ve iyileştirme önerileri
**Tartışılacak ödünleşimler (trade-off)**
- Eventual consistency: müşteri siparişin onaylandığını hemen değil, birkaç yüz ms sonra görür.
- Tek Postgres sunucusu: mantıksal izolasyon var ama fiziksel değil; sunucu tek hata noktası.
- Tek node Kafka: geliştirme için yeterli, üretimde en az 3 broker ve replication factor 3 gerekir.
- Senkron çağrı yok: dayanıklılık artar, ama veri kopyaları (replica) ve event şemalarının yönetimi gerekir.
- Orkestrasyon: akış merkezi ve anlaşılır, ama Order servisi daha fazla sorumluluk taşır.
- Veri kopyaları (replica): Order menüyü kendisi tuttuğu için Restaurant'a bağımlı değil, ama yeni restoran ya da menü değişikliği kısa bir süre gecikmeli görünür (K80).
- Polling publisher gecikmesi: saga süresinin çoğu outbox'un 0,5 sn'lik okuma aralığından gelir (~1,9 sn/sipariş). Aralığı kısaltmak DB yükünü artırır; CDC (Debezium) bu gecikmeyi kaldırır.
- Tek atama kilidi (K101): doğruluk için tüm atamalar sıraya girer. Binlerce kuryede darboğaz olur; bölge (zone) bazlı kilit ya da atamayı tek bir işçiye vermek gerekir.
- Saga zaman aşımı süresi (30 sn): kısa tutulursa yavaş ama sağlam bir katılımcının işi boşuna geri sarılır (sonra iade edilir); uzun tutulursa müşteri daha uzun bekler. Kart onaylanıp hemen iade edilebilir, bu da gerçek dünyada müşterinin hesabında geçici bir provizyon demektir.
- Geçici hatada süresiz bekleme: mesaj kaybolmaz ama o partition'daki sonraki mesajlar da bekler (sıra korunur). Kalıcı hatayı geçici sanmak partition'ı kilitler; sınıflandırma bu yüzden dar tutuldu.
- İzleme maliyeti: her istek ve mesaj span üretir (%100 örnekleme). Demo hacminde ihmal edilebilir; yüksek trafikte oranla ya da kuyruk tabanlı (tail-based) örnekleme gerekir. Uzun yaşayan sipariş trace'i (dakikalar süren teslimat) tek trace'te değil, istek başına ayrı trace'lerde görünür.
- CQRS: okuma modeli birkaç yüz ms geriden gelir (S19); yazma tarafının (Order) cevabı ile müşterinin listesi bir an farklı olabilir. Karşılığında liste tek sorguyla, servisler arası join olmadan döner ve Order/Kitchen/Delivery kapalıyken bile okunabilir.

**Test stratejisi**
- Piramit: ~250 unit/servis testi (Python: domain durum makineleri, saga adımları ve compensation, consumer idempotency/DLQ, servis API'leri gerçek DB ile; frontend: sepet, biçimleme, saat seçimi, form şeması) → 10 API e2e senaryosu → 1 arayüz duman testi.
- E2E kapsamı: mutlu yol (teslim edildi), kart reddi compensation'ı, kabul öncesi iptal (Cancel Order sagası), geç iptal reddi, iptal–kabul yarışında semantic lock, Idempotency-Key, minimum tutar, menü değişikliğinin Order kopyasına ulaşması, yetki ve header sahteciliği, CQRS listesi.
- Otomatik teste girmeyenler (elle doğrulandı, §1.14): saga zaman aşımı (servis durdurmak gerekir), DLQ, `--scale` ile kopya durdurma, rate limit. Chaos testi (servisleri rastgele durdurma) bir iyileştirme önerisi.

**İyileştirme önerileri** (kapsam dışı bırakılanlar)
- Event sourcing (Böl. 6)
- Kubernetes ile dağıtım, service mesh
- Polling yerine Debezium CDC (transaction log tailing)
- Consumer-driven contract testleri (event şemaları için, ör. Pact)
- E2E'de saga zaman aşımı ve servis kesintisi senaryoları (Testcontainers / chaos testi)
- API composition / BFF
- Revise Order sagası (kabul öncesi adet değişikliği; yeni tutar için yeniden yetkilendirme, ticket güncelleme, başarısızlıkta eski siparişe dönüş), kurye konum takibi, servis bölgesi kontrolü
- Merkezi log toplama (Loki/ELK), Prometheus alarm kuralları (Alertmanager), Jaeger için kalıcı depolama, log ↔ trace bağlantısının Grafana'da kurulması
- Her servise ayrı veritabanı sunucusu, Kafka cluster'ı
- HTTPS (Traefik + Let's Encrypt)
- Refresh token ve token iptali (logout/blacklist); HS256 yerine RS256 + JWKS (servisler public key ile doğrulayabilir)
- Restoran bilgisi güncelleme (`RestaurantUpdated`) ve restoranı kapatma/açma
- Cache geçersiz kılmanın event'le yapılması (restaurant.events'i dinleyen bir invalidator); çok bölgeli kurulumda gerekli
- Login için hesap bazlı kilitleme (IP bazlı rate limit gateway'de var); dağıtık rate limit (birden fazla Traefik kopyasında ortak sayaç, Redis)
- Python 3.14'e geçiş, Alembic loglarının da JSON olması
- Idempotency-Key ile gelen tekrarlanan istekte gövdenin de aynı olduğunun kontrolü (gövde hash'i; farklıysa 422) ve anahtarların belirli süre sonra silinmesi
- Gerçek ödeme altyapısında kart numarası yerine ödeme sağlayıcısının token'ı (tokenization)
- Konuma göre kurye ataması (en yakın kurye) ve bölge bazlı atama kilidi
- DLQ için yeniden işleme aracı (seçilen mesajları asıl topic'e geri yazma) ve DLQ'ya düşünce alarm
- Circuit breaker (Traefik `circuitBreaker` middleware) ve DB yokken 503 + `Retry-After`
- Order History için Mongo replica set (yüksek erişilebilirlik) ve replay'in servisi durdurmadan yapılması (yeni koleksiyona kurup adını değiştirme); çok büyük event geçmişi için snapshot ya da arşiv (event'ler şu an süresiz saklanıyor, K149)

**Kod incelemesinden çıkan iyileştirme önerileri** (§1.18; ödev kapsamında düzeltilmedi)
- *Saga operasyonu:* FAILED sagalar için listeleme/yeniden deneme aracı, `saga_failed_total` metriği ve alarm; şu an yalnızca log var. Saga durumu adım sırası (index) olarak saklanıyor: tanım değişirse yarıda kalan sagalar için saga versiyonlama gerekir.
- *İş kuralları:* restoran siparişi reddedebiliyor (K160) ama kabul için süre yok: restoran hiç cevap vermezse sipariş "restoranın onayı bekleniyor"da kalır (Kitchen'da bir zaman aşımı bekçisi, ret akışını kullanarak otomatik reddedebilir). Sipariş anında fiyat değişmişse müşterinin gördüğü tutarla karşılaştırma (`expected_total`, farklıysa 409). Menü düzenlemede optimistic locking (versiyon numarası; iki sekmeden düzenlemede son yazan kazanıyor).
- *Event sözleşmeleri:* payload'lar `dict` olarak okunuyor; her event için versiyonlu Pydantic modeli ve üretici–tüketici contract testi.
- *Mesajlaşma ölçeği:* consumer mesajları tek tek, outbox her mesajı onay bekleyerek gönderiyor; partition bazında paralel işleme ve toplu gönderim. Order'da restoran event'leri ile saga cevapları da ayrı consumer group'ta olmalı (biri geçici hatada beklerken diğeri etkilenmesin); `kitchen.events` için bu yapıldı (K163). `processed_messages` için temizlik politikası.
- *Order History:* aynı sipariş için ilk iki event farklı kopyalarda aynı anda işlenirse upsert yarışında biri "tekrar" sanılıp kaybolabilir (`DuplicateKeyError`'da bir kez yeniden deneme).
- *Güvenlik:* Kafka, Kafka UI, Postgres, Mongo, Redis ve Traefik paneli auth'suz ve tüm arayüzlere açık (geliştirme kolaylığı; en azından `127.0.0.1`'e bağlanmalı). Kullanıcı rolünü kayıtta kendisi seçiyor. Servisler `X-User-Id`'ye ağ izolasyonu sayesinde güveniyor. Token localStorage'da (XSS'e açık; httpOnly cookie).
- *Çalıştırma:* migration'lar her container açılışında çalışıyor; boş DB'de çok kopya aynı anda açılırsa yarışır (ayrı bir migration job'ı ya da advisory lock). Argon2 hash'i event loop'u blokluyor (thread pool). Sipariş toplamı `NUMERIC(10,2)`; çok büyük siparişte taşabilir.
- *Kod yapısı:* Kafka handler'ları da `service.py` üzerinden çalışabilir (K154).
- *Arayüz:* polling yerine Server-Sent Events (mutfak ve kurye ekranları); sipariş geçmişinde sayfalama (şu an son 50 sipariş).

### 3.6 Video için gösterilecekler
Seçilen sahneler ve anlatım metni: `report/video_senaryosu.md` (K179).
- `make up` ile tek komutla ayağa kalkış; Traefik panelinde servislerin otomatik keşfi.
- Mutlu yol: sipariş → saga adımları (Kafka UI'da mesajlar) → onay.
- Kart reddi → compensation.
- Restoranın reddi (neden seçerek) → müşteride "Restoran reddetti" ve ödeme iadesi; kuryenin teslimatı bırakması → teslimat diğer kuryeye geçer.
- İptal ve geç kalmış iptal (semantic lock).
- Bir servisi durdurup sipariş vermek → servis geri gelince saga'nın tamamlanması.
- Saga zaman aşımı: consumer servisini durdur → sipariş ~30 sn'de "Reddedildi (SAGA_TIMEOUT)"; accounting'i durdur → sipariş bekler, accounting gelince ödeme önce onaylanıp sonra iade edilir.
- `make dlq`: bozuk bir mesajın DLQ'da nedeniyle görünmesi, servisin çalışmaya devam etmesi.
- `--scale order=2`: Traefik'te iki server, sipariş akarken bir kopyayı durdurmak → hata yok.
- Login'e hızlı istek → 429.
- `make seed` ile hazır demo verisi.
- **Üç rol yan yana** (üç pencere): müşteri sipariş verir → mutfakta "Yeni sipariş" bildirimi, saat seçip kabul → kuryeye teslimat atanır ("Teslim aldım" pasif) → restoran hazırlıyor/hazır → kurye teslim alır/eder → müşteri ekranında durum ve zaman çizelgesi kendiliğinden ilerler. Ayrıca yeni restoran sahibinin kayıt olup restoranını ve menüsünü oluşturması, fiyat değişikliğinin müşteri menüsüne yansıması.
- Arayüz (http://localhost:8085): ayse@example.com ile giriş → restoran → sepete ürün → sipariş → detayda durumun kendiliğinden ilerlemesi ve zaman çizelgesi; `…0002` kartla "Reddedildi – Kart reddedildi"; "İptal et"; Pide Salonu'nda minimum tutar uyarısı; restoran hesabıyla girişte `/kitchen`'a yönlendirme.
- Jaeger'da bir siparişin tüm servislerdeki izi (tek trace, gateway'den order-history'ye); loglarda aynı `request_id` ve `trace_id`.
- Grafana panosu: siparişler verilirken istek/sn, p95 gecikme ve Kafka mesaj grafiklerinin hareketi; Prometheus Targets sayfası.
