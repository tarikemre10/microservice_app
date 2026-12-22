# Food Delivery App – Uygulama Planı

BLM5126 dönem projesi · Son teslim: **28 Aralık 2026, 16:50**
Konu: Restoran paket servis sistemi · Kaynak: kitaptaki FTGO örneği (*Microservices Patterns* – C. Richardson)

## Kararlar

| Konu | Karar |
|---|---|
| Dil / iskelet | Python 3.13 + FastAPI (uv workspace, SQLAlchemy 2.0 async); `full-stack-fastapi-template` servis iskeleti (microservice chassis) olarak kullanılır |
| İş servisleri | Consumer, Restaurant, Order, Kitchen, Accounting, Delivery |
| Destek servisleri | Auth (JWT), Order History (CQRS) |
| Veritabanı | Tek PostgreSQL sunucusu, servis başına ayrı DB ve kullanıcı · Order History için MongoDB |
| Mesajlaşma | Kafka (KRaft) + Kafka UI |
| Güvenilirlik | Transactional outbox (polling publisher) + idempotent consumer |
| Saga | Create Order ve Cancel Order sagaları, orkestrasyon tabanlı (Order Service içinde) |
| API Gateway | Traefik (yönlendirme, ForwardAuth, rate limit, CORS) |
| Service discovery | Docker provider (platform tarafından sağlanan discovery) |
| Cache | Redis – restoran/menü okumaları |
| Gözlemlenebilirlik | Health check, JSON log + correlation id, OpenTelemetry + Jaeger |
| Arayüz | React (template'ten), rol bazlı: müşteri, restoran, kurye |
| Test / CI | Unit + uçtan uca saga testleri, GitHub Actions |
| Çalıştırma | Docker Compose |
| Rapor | Word (.docx), diyagramlar PlantUML |

**Kapsam dışı** (raporda iyileştirme önerisi olarak yer alacak): Event sourcing, Kubernetes, service mesh, Debezium CDC, contract testleri, API composition, Revise Order sagası, kurye konum takibi, Prometheus/Grafana.

## Kurallar
- Her aşama bir kez planlanıp bir kez uygulanır. Aşama kendi unit testleriyle birlikte biter ve sonunda commit atılır.
- Aşama bitince buradaki kutucuk işaretlenir.
- **Aşama planı kısa ve sade olur:** Karmaşık dil ve gereksiz detay kullanılmaz. Plan, yapılacak işin mantığını anlatmaya odaklanır.
- **Soru sorulur:** Planlamada nasıl uygulanacağıyla ilgili sorular sorulur. Karar gerektiren her yerde sormaktan çekinilmez.
- **Kararlar katı değildir:** Yukarıdaki "Kararlar" tablosu gerekirse değiştirilebilir, ama değişiklik önce sorulur ve onay alınmadan yapılmaz.
- **`rapor.md` her aşamada güncellenir:** Aşama bitmeden, o aşamada verilen kararlar (gerekçe ve alternatifleriyle), karşılaşılan sorunlar ve çözümleri, rapora eklenmesi gerekenler `rapor.md`'ye yazılır ve aşamanın commit'ine dahil edilir.

## Aşamalar

### Faz 0 – Analiz
- [x] **0. Domain analizi:** Senaryolar, işlevsel olmayan gereksinimler, servis ayrıştırması, event/komut kataloğu, saga adımları ve servis API listesi `docs/` altına yazılır. Kodlamanın ve raporun temeli.

### Faz 1 – Altyapı
- [x] **1. Repo ve altyapı iskeleti:** `git init`, klasör yapısı, `.env.example`, Makefile. Compose'da Traefik, Kafka + Kafka UI, Postgres, MongoDB, Redis ve Jaeger ayağa kalkar.
- [x] **2. Ortak chassis – çekirdek:** Template backend'inden `libs/common` ve servis şablonu çıkarılır: config, DB/Alembic, JSON log + correlation id, health endpoint'leri, Dockerfile. Örnek bir servisle doğrulanır.
- [x] **3. Ortak chassis – mesajlaşma:** Kafka producer/consumer, event zarfı (envelope) şeması, outbox tablosu + polling publisher, idempotent consumer, komut/cevap (command/reply) yardımcıları.

### Faz 2 – Servisler
- [x] **4. Auth servisi + gateway güvenliği:** Rollü kullanıcılar, kayıt/giriş, JWT. Traefik ForwardAuth ile doğrulama yapılır, servislere kullanıcı/rol header'ı geçer.
- [x] **5. Consumer + Restaurant servisleri:** Müşteri profili ve saga'daki "müşteriyi doğrula" adımı. Restoran/menü yönetimi, Redis cache, `Restaurant*`/`Menu*` event'leri.
- [x] **6. Order servisi – domain:** Order aggregate ve durum makinesi, restoran menüsünün event'lerle tutulan kopyası (replica), sipariş oluşturma/sorgulama API'si.
- [x] **7. Kitchen + Accounting servisleri:** Ticket yaşam döngüsü (oluştur/onayla/reddet/kabul/hazır) ve ödeme yetkilendirme simülasyonu (reddedilen kart kuralı). Saga katılımcısı olarak komut karşılayıcılar.
- [x] **8. Create Order + Cancel Order sagaları:** Order Service'te orkestratör, kalıcı saga durumu, compensating transaction'lar, semantic lock. Mutlu yol, reddedilen kart, geçersiz müşteri ve (geç kalmış) iptal senaryoları çalışır.
- [x] **9. Delivery servisi:** Kurye kaydı ve müsaitliği. Ticket kabul edilince teslimat planlanır, teslim alındı ve teslim edildi adımları işlenir.
- [x] **10. Order History servisi (CQRS):** Tüm event'lerden MongoDB okuma modeli oluşur. Idempotent güncelleme, müşteriye göre filtreli sorgu, Kafka'dan yeniden oluşturma (replay).

### Faz 3 – Kesişen konular
- [x] **11. Gözlemlenebilirlik:** OpenTelemetry ile HTTP ve Kafka üzerinden uçtan uca izleme (Jaeger), loglarda trace id, Prometheus + Grafana metrikleri, compose healthcheck'leri.
- [x] **12. Dayanıklılık:** Traefik rate limit/retry, consumer retry + dead letter topic, saga zaman aşımı. Servisin `--scale` ile çoğaltılması ve demo için seed verisi.

### Faz 4 – Arayüz
- [x] **13. Frontend temel + müşteri ekranları:** Template'in sadeleştirilmesi, login, rol bazlı yönlendirme. Restoran/menü, sepet, sipariş verme ve sipariş geçmişi ekranları.
- [x] **14. Restoran ve kurye ekranları:** Ticket kabul/hazır ve teslim al/teslim et akışları, sipariş durumunun canlı güncellenmesi (polling).

### Faz 5 – Test ve CI
- [x] **15. Uçtan uca testler + CI:** Compose üzerinde mutlu yol ve compensation senaryoları. GitHub Actions'ta lint, unit ve e2e testleri.
- [x] **15b. Kod incelemesi:** Bulunan hataların düzeltilmesi (compensation, sepet, Kafka saklama süresi, eşzamanlı kayıt, validasyon, CI) ve servis içi katmanların standartlaştırılması (`api.py` / `schemas.py` / `service.py`).

### Faz 6 – Teslim
- [x] **16. README ve temiz kurulum:** Kurulum/çalıştırma rehberi ve template'e kaynak gösterimi. Temiz klondan tek komutla ayağa kalktığı doğrulanır.
- [x] **16b. Restoranın reddi ve kuryenin teslimatı bırakması:** Restoran kabul etmeden önce siparişi nedenle reddeder (Decline Order Saga: ödeme geri alınır, sipariş iptal edilir). Kurye teslim almadan önce teslimatı bırakır, teslimat başka kuryeye atanır.
- [x] **17. UML diyagramları:** Use case, analiz domain modeli, tasarım sınıf/aggregate diyagramları, durum makineleri, saga sequence, bileşen ve deployment diyagramları (PlantUML → PNG).
- [ ] **18. Rapor I (.docx):** Konu tanımı, senaryolar, işlevsel olmayan gereksinimler, analiz modeli.
- [ ] **19. Rapor II (.docx):** Tasarım modeli, mimari tasarım (bileşenler, desenler, gerekçeler), değerlendirme ve iyileştirme önerileri.
- [ ] **20. Video senaryosu:** En fazla 5 dakikalık anlatım metni ve demo adımları. Kayıttan önce son prova.

## Takvim (hedef)

| Tarih | Aşamalar |
|---|---|
| 19–20 Ara | 0–3 |
| 21–23 Ara | 4–10 |
| 24 Ara | 11–12 |
| 25 Ara | 13–14 |
| 26 Ara | 15–17 |
| 27 Ara | 18–20, video çekimi |
| 28 Ara 16:50 | Teslim |
