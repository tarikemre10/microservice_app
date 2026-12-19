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
| K1 | Konu: **FTGO restoran paket servis sistemi** (kitabın örneği) | E-ticaret, sohbet uygulaması | Raporun her bölümünün kitapta karşılığı var (Böl. 2: ayrıştırma, Böl. 4: saga, Böl. 5: aggregate, Böl. 7: CQRS, Böl. 8: gateway, Böl. 11: gözlemlenebilirlik). Önceki CQRS ödevi de FTGO'nun Order History görünümüne dayanıyordu. Elimizdeki e-ticaret projesi sadece CRUD ve senkron REST'ti; sohbet uygulaması ise 5 servise doğal olarak bölünmüyordu. |
| K2 | `full-stack-fastapi-template` **servis iskeleti (chassis)** olarak kullanılır, olduğu gibi kullanılmaz | Template'in üzerine doğrudan yazmak | Template bir monolit (tek backend, tek DB). Üzerine yazılsaydı sonuç mikroservis olmazdı. Kitabın *Microservice chassis* deseni (s. 379) ortak altyapının bir iskeletten alınmasını önerir. Template MIT lisanslı; raporda ve README'de kaynak gösterilecek. |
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
| K31 | Araç arayüzleri **ayrı portlarda** (Traefik 8090, Kafka UI 8081, Jaeger 16686) | `*.localhost` alt alan adları bazı sistemlerde sorun çıkarabilir. |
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

**Bilinen küçük eksikler**
- Container açılırken Alembic'in 2 satırlık logu JSON değil, düz metin olarak çıkıyor (uygulama başlamadan önce yazılıyor).

---

## 3. Rapora eklenecekler
Ödevin istediği bölümlere göre düzenlenmiştir.

### 3.1 Konu tanımı, senaryolar, işlevsel olmayan gereksinimler
- Kaynak: `docs/requirements.md`. İçinde konu tanımı, 3 aktör, 12 kullanıcı hikâyesi, 8 Given/When/Then senaryosu ve 8 işlevsel olmayan gereksinim var.
- Her işlevsel olmayan gereksinim için "nasıl karşılanır" sütunu var; raporda gerçekleşen çözümlerle güncellenecek.

### 3.2 Analiz modeli
- Kaynak: `docs/domain.md`: analiz domain modeli (isimlerden sınıflar), sistem operasyonları (fiillerden komutlar ve sorgular), kritik operasyonların ön ve son koşulları.
- Kitabın Böl. 2.1'deki 3 adımlı yöntemi anlatılacak: sistem operasyonlarını bul → servisleri belirle → servis API'lerini ve işbirliklerini belirle.
- Diyagramlar: use case diyagramı, analiz sınıf diyagramı.

### 3.3 Tasarım modeli
- Kaynak: `docs/messaging.md`: Order, Ticket ve Delivery durum makineleri, saga adımları.
- Diyagramlar: servis bazında aggregate/sınıf diyagramları, durum makineleri, Create Order ve Cancel Order saga sequence diyagramları.
- Anlatılacak kitap kavramları: aggregate, domain event, semantic lock, compensatable/pivot/retriable işlemler.

### 3.4 Mimari tasarım
- Kaynak: `docs/services.md`: servis listesi, sahip olunan veri, API'ler, işbirlikleri, altyapı bileşenleri.
- Diyagramlar: bileşen diyagramı (servisler + Kafka + DB'ler + gateway), deployment diyagramı (Docker Compose, network, portlar).
- **Kullanılan desenler tablosu** (kitap sayfalarıyla): Microservice architecture, Decompose by business capability, API gateway, Access token, Server-side discovery / 3rd party registration, Messaging, Transactional outbox + polling publisher, Idempotent consumer, Saga (orkestrasyon), Semantic lock, CQRS, Database per service, Microservice chassis, Externalized configuration, Health check API, Log aggregation (JSON log), Distributed tracing, Deploy a service as a container.
- **Teknoloji seçimleri ve gerekçeleri:** Bölüm 1'deki K tablosu özetlenecek.
- **Hocanın örneğiyle karşılaştırma** (`microservices-sample`): Zuul ↔ Traefik, Consul ↔ Docker discovery, RabbitMQ ↔ Kafka, Mongo+MySQL ↔ Postgres+Mongo+Redis, ELK ↔ JSON log + Jaeger.
- **Template kullanımı:** `full-stack-fastapi-template`'ten alınanlar (config yapısı, Alembic, uv'li Dockerfile adımları, prestart mantığı, React arayüz) ve bizim yazdıklarımız açıkça ayrılacak.

### 3.5 Değerlendirme, tartışma ve iyileştirme önerileri
**Tartışılacak ödünleşimler (trade-off)**
- Eventual consistency: müşteri siparişin onaylandığını hemen değil, birkaç yüz ms sonra görür.
- Tek Postgres sunucusu: mantıksal izolasyon var ama fiziksel değil; sunucu tek hata noktası.
- Tek node Kafka: geliştirme için yeterli, üretimde en az 3 broker ve replication factor 3 gerekir.
- Senkron çağrı yok: dayanıklılık artar, ama veri kopyaları (replica) ve event şemalarının yönetimi gerekir.
- Orkestrasyon: akış merkezi ve anlaşılır, ama Order servisi daha fazla sorumluluk taşır.

**İyileştirme önerileri** (kapsam dışı bırakılanlar)
- Event sourcing (Böl. 6)
- Kubernetes ile dağıtım, service mesh
- Polling yerine Debezium CDC (transaction log tailing)
- Consumer-driven contract testleri
- API composition / BFF
- Revise Order sagası, kurye konum takibi, servis bölgesi kontrolü
- Prometheus + Grafana metrikleri, merkezi log toplama (Loki/ELK)
- Her servise ayrı veritabanı sunucusu, Kafka cluster'ı
- HTTPS (Traefik + Let's Encrypt)
- Python 3.14'e geçiş, Alembic loglarının da JSON olması

### 3.6 Video için gösterilecekler
- `make up` ile tek komutla ayağa kalkış; Traefik panelinde servislerin otomatik keşfi.
- Mutlu yol: sipariş → saga adımları (Kafka UI'da mesajlar) → onay.
- Kart reddi → compensation.
- İptal ve geç kalmış iptal (semantic lock).
- Bir servisi durdurup sipariş vermek → servis geri gelince saga'nın tamamlanması.
- Jaeger'da bir siparişin tüm servislerdeki izi; loglarda aynı `request_id`.
