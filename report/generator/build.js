const fs = require("fs");
const { d, FONT, p, h1, h2, h3, bullets, figure, figurePair, table, runs } = require("./lib");

const OUT = process.argv[2] || "rapor.docx";
const C = d.AlignmentType.CENTER;

// ---------------------------------------------------------------- cover
const coverLine = (text, size, opts = {}) =>
  new d.Paragraph({
    alignment: C,
    spacing: { after: opts.after ?? 120, before: opts.before ?? 0 },
    children: [new d.TextRun({ text, size, bold: opts.bold, color: opts.color, font: FONT })],
  });

const cover = [
  coverLine("YILDIZ TEKNİK ÜNİVERSİTESİ", 28, { bold: true, before: 1200 }),
  coverLine("BLM5126 İleri Yazılım Mimarisi", 26, { after: 60 }),
  coverLine("2026–2027 Güz Yarıyılı · Dönem Projesi (Final)", 22, { after: 1600 }),
  coverLine("Food Delivery App", 48, { bold: true, color: "1F3864", after: 120 }),
  coverLine("Mikroservis Mimarisine Dayalı Paket Servis Sistemi", 30, { color: "1F3864", after: 200 }),
  coverLine("Proje Raporu", 26, { after: 2400 }),
  coverLine("Hazırlayan: [Ad Soyad]", 24, { after: 60 }),
  coverLine("Öğrenci No: [Öğrenci No]", 24, { after: 60 }),
  coverLine("Ders Sorumlusu: [Öğretim Üyesi]", 24, { after: 60 }),
  coverLine("Kaynak kod: [GitHub bağlantısı ya da yüklenen paket]", 22, { after: 1200 }),
  coverLine("Aralık 2026", 22),
];

const toc = [
  new d.Paragraph({
    pageBreakBefore: true,
    spacing: { after: 240 },
    children: [new d.TextRun({ text: "İçindekiler", bold: true, size: 32, font: FONT, color: "1F3864" })],
  }),
  new d.TableOfContents("İçindekiler", { hyperlink: true, headingStyleRange: "1-2" }),
];

// ---------------------------------------------------------------- 1. Giriş
const s1 = [
  h1("1. Giriş ve Konu Tanımı"),
  h2("1.1 Konu"),
  p(
    "**Food Delivery App**, müşterilerin restoranlardan yemek siparişi verdiği, restoranların siparişleri hazırladığı ve kuryelerin teslim ettiği bir paket servis sistemidir. Alan modeli, Chris Richardson’ın _Microservices Patterns_ kitabındaki FTGO (Food To Go) örneğine dayanır. Kitabın ayrıştırma (Böl. 2), mesajlaşma (Böl. 3), saga (Böl. 4), aggregate (Böl. 5), CQRS (Böl. 7), API gateway (Böl. 8) ve gözlemlenebilirlik (Böl. 11) bölümlerinin her biri projede uygulanmış bir karşılığa sahiptir.",
  ),
  p(
    "Sistemde üç kullanıcı rolü vardır: **müşteri** restoranları gezer, sipariş verir, siparişini izler ve gerekirse iptal eder; **restoran sahibi** restoranını ve menüsünü yönetir, gelen siparişi kabul eder ya da reddeder ve hazırlar; **kurye** müsaitliğini bildirir, kendisine atanan teslimatı teslim alıp teslim eder ya da teslim almadan bırakabilir.",
  ),
  h2("1.2 Çözümün özeti"),
  p(
    "Çözüm, her biri tek bir iş yeteneğinden sorumlu **sekiz servisten** oluşur: auth, consumer, restaurant, order, kitchen, accounting, delivery ve order-history. Servisler birbirini senkron HTTP ile çağırmaz; bütün işbirliği **Kafka** üzerinden event, komut ve cevap mesajlarıyla yürür. Her servisin kendi veritabanı vardır (PostgreSQL; okuma modeli için MongoDB, menü önbelleği için Redis). Dış dünyaya tek giriş noktası **Traefik** API gateway’idir. Servisler arası tutarlılık üç orkestrasyon tabanlı **saga** ile sağlanır. Sistem React tabanlı, rol bazlı bir web arayüzüyle birlikte Docker Compose üzerinde tek komutla (`make up`) ayağa kalkar.",
  ),
  ...table(
    "Kullanılan teknolojiler",
    ["Katman", "Teknoloji"],
    [
      ["Servisler", "Python 3.13, FastAPI, SQLAlchemy 2 (async), Alembic, Pydantic; ortak kütüphane `fd_common` (microservice chassis)"],
      ["Mesajlaşma", "Apache Kafka 3.9 (KRaft, 10 topic, 3 partition), Kafka UI"],
      ["Veri", "PostgreSQL 18 (servis başına ayrı veritabanı ve kullanıcı), MongoDB 8 (CQRS okuma modeli), Redis 8 (önbellek)"],
      ["Gateway", "Traefik 3.7: yönlendirme, ForwardAuth, rate limit, retry, Docker ile servis keşfi"],
      ["Gözlemlenebilirlik", "OpenTelemetry + Jaeger (dağıtık izleme), Prometheus + Grafana (metrik), JSON log"],
      ["Arayüz", "React, TypeScript, Vite, TanStack Router/Query, Tailwind, shadcn/ui; nginx"],
      ["Test ve dağıtım", "pytest, Vitest, Playwright, GitHub Actions; Docker Compose"],
    ],
    [1, 4],
  ),
  p(
    "Raporun 2. bölümü gereksinimleri, 3. bölümü analiz modelini, 4. bölümü tasarım modelini, 5. bölümü mimari tasarımı, 6. bölümü ise çözümün değerlendirmesini ve iyileştirme önerilerini içerir. Bütün diyagramlar PlantUML ile üretilmiştir (kaynakları `docs/uml/`). Projede verilen 172 kararın ve karşılaşılan 46 sorunun tam listesi kaynak koddaki `rapor.md` karar günlüğündedir; bu raporda en önemlileri özetlenmiştir.",
  ),
];

// ---------------------------------------------------------------- 2. Gereksinimler
const s2 = [
  h1("2. Gereksinimler", false),
  h2("2.1 Kullanıcı hikâyeleri"),
  p("Gereksinimler aktör bazında kullanıcı hikâyeleri olarak toplanmıştır (U: ortak, M: müşteri, R: restoran, K: kurye)."),
  ...table(
    "Kullanıcı hikâyeleri",
    ["Kod", "Aktör", "Hikâye"],
    [
      ["U1", "Hepsi", "Rolümü seçerek kayıt olabilir ve giriş yapabilirim."],
      ["M1", "Müşteri", "Restoranları ve menülerini görüntüleyebilirim."],
      ["M2", "Müşteri", "Bir restorandan, adres ve kart bilgisi vererek sipariş verebilirim."],
      ["M3", "Müşteri", "Siparişlerimin güncel durumunu ve geçmişini görebilirim."],
      ["M4", "Müşteri", "Restoran kabul etmeden önce siparişimi iptal edebilirim."],
      ["R1", "Restoran", "Restoranımı (ad, adres, minimum sipariş tutarı) oluşturabilirim."],
      ["R2", "Restoran", "Menümü düzenleyebilirim (ürün ekle/çıkar, fiyat değiştir)."],
      ["R3", "Restoran", "Gelen siparişi, hazır olacağı saati belirterek kabul edebilirim."],
      ["R4", "Restoran", "Siparişin hazırlanmaya başladığını ve hazır olduğunu bildirebilirim."],
      ["R5", "Restoran", "Gelen siparişi, kabul etmeden önce bir nedenle reddedebilirim."],
      ["K1", "Kurye", "Müsait / müsait değil durumumu değiştirebilirim."],
      ["K2", "Kurye", "Bana atanan teslimatı ve alım/teslim adreslerini görebilirim."],
      ["K3", "Kurye", "Siparişi teslim aldığımı ve müşteriye teslim ettiğimi bildirebilirim."],
      ["K4", "Kurye", "Atanan teslimatı teslim almadan bırakabilirim; teslimat başka kuryeye verilir."],
    ],
    [0.7, 1.2, 8],
  ),
  ...figure("use-case", "Use case diyagramı", 12, 13.5),
  h2("2.2 Senaryolar"),
  p(
    "Hikâyeler, kabul kriteri olarak kullanılan Given/When/Then senaryolarıyla somutlaştırılmıştır. Senaryoların çoğu uçtan uca testlerle otomatik olarak doğrulanır (bkz. 6.1).",
  ),
  ...table(
    "Senaryolar (özet)",
    ["#", "Senaryo", "Beklenen sonuç"],
    [
      ["S1", "Geçerli kartla sipariş", "Müşteri doğrulanır, ticket oluşur, kart yetkilendirilir; sipariş APPROVED, ticket AWAITING_ACCEPTANCE."],
      ["S2", "Kart reddi (sonu 0002)", "Compensation: ticket CREATE_REJECTED, sipariş REJECTED."],
      ["S3", "Geçersiz sepet", "Minimum tutar altı ya da menüde olmayan ürün: sipariş oluşmaz, saga başlamaz."],
      ["S4", "Siparişin kabulü", "Ticket ACCEPTED; teslimat oluşur ve müsait kuryeye atanır, yoksa bekler."],
      ["S5", "Kabul öncesi iptal", "Sipariş CANCEL_PENDING, ticket iptal, ödeme iadesi; sipariş CANCELLED."],
      ["S6", "Geç kalmış iptal", "Restoran kabul etmişse iptal reddedilir, sipariş APPROVED kalır."],
      ["S7", "Teslimat", "Teslimat PICKED_UP → DELIVERED; kurye yeniden müsait, bekleyen teslimatı alır."],
      ["S8", "Servis kesintisi", "Accounting kapalıyken sipariş bekler; servis gelince saga kaldığı yerden tamamlanır."],
      ["S9", "Restoranın reddi", "Ticket DECLINED, ödeme iadesi, sipariş CANCELLED; müşteri nedeni görür."],
      ["S10", "Kuryenin bırakması", "Kurye molaya geçer; teslimat başka müsait kuryeye atanır ya da bekler."],
    ],
    [0.6, 2.2, 7],
  ),
  h2("2.3 İşlevsel olmayan gereksinimler"),
  ...table(
    "İşlevsel olmayan gereksinimler ve karşılanma biçimleri",
    ["Kategori", "Gereksinim", "Nasıl karşılandı"],
    [
      ["Ölçeklenebilirlik", "Her servis bağımsız çoğaltılabilmeli.", "Durumsuz servisler, Kafka consumer group, Traefik yük dengeleme; `--scale order=2` ile gösterildi."],
      ["Dayanıklılık", "Bir servisin çökmesi sistemi durdurmamalı, mesaj kaybolmamalı.", "Asenkron mesajlaşma, transactional outbox, Kafka kalıcılığı, retry + dead letter topic, saga zaman aşımı."],
      ["Tutarlılık", "Servisler arası işlemler sonunda tutarlı olmalı.", "Saga + compensating transaction, semantic lock, idempotent consumer."],
      ["Performans", "Menü okumaları hızlı; sipariş sorguları servisler arası join gerektirmemeli.", "Redis önbellek (cache-aside), CQRS okuma modeli."],
      ["Güvenlik", "Yalnızca yetkili roller ilgili işlemleri yapabilmeli; hassas veri saklanmamalı.", "JWT, gateway’de ForwardAuth, rol kontrolü, Argon2 parola özeti, kartın yalnızca son 4 hanesi."],
      ["Gözlemlenebilirlik", "Bir siparişin tüm servislerdeki yolu izlenebilmeli.", "Health check, JSON log + trace id, OpenTelemetry + Jaeger, Prometheus + Grafana."],
      ["Bağımsız dağıtım", "Servisler ayrı derlenip dağıtılabilmeli.", "Servis başına container ve veritabanı, ortak chassis kütüphanesi."],
      ["Test edilebilirlik", "İş kuralları ve sagalar otomatik test edilebilmeli.", "Saf Python domain katmanı, servis testleri, uçtan uca testler, CI."],
    ],
    [1.5, 3, 4.5],
  ),
];

// ---------------------------------------------------------------- 3. Analiz modeli
const s3 = [
  h1("3. Analiz Modeli", false),
  h2("3.1 Yöntem"),
  p(
    "Analizde kitabın Bölüm 2’de önerdiği üç adımlı yöntem izlenmiştir: (1) kullanıcı hikâyelerindeki **isimlerden** domain sınıfları, **fiillerden** sistem operasyonları çıkarılır; (2) sistem **iş yeteneklerine göre** servislere ayrıştırılır; (3) her operasyon bir servise atanır ve servislerin API’leri ile işbirlikleri belirlenir.",
  ),
  ...figure("analysis-domain", "Analiz domain modeli (kavramsal sınıflar)", 14, 13),
  p(
    "Analiz modeli tüm sistemin ortak sözlüğüdür. Tasarımda her servis bu modelin yalnızca kendi parçasının sahibi olur: örneğin Order sınıfı Order servisine, Ticket sınıfı Kitchen servisine aittir; Order ile Ticket arasındaki ilişki bir veritabanı ilişkisi değil, aynı kimliği (orderId) taşıyan iki ayrı aggregate’tir.",
  ),
  h2("3.2 Sistem operasyonları"),
  ...table(
    "Sistem operasyonları",
    ["Aktör", "Komutlar (veriyi değiştirir)", "Sorgular"],
    [
      ["Hepsi", "`register()`, `login()`", "–"],
      ["Müşteri", "`createOrder()`, `cancelOrder()`", "`findRestaurants()`, `getRestaurant()`, `findOrderHistory()`, `getOrderDetails()`"],
      ["Restoran", "`createRestaurant()`, `reviseMenu()`, `acceptOrder()`, `declineOrder()`, `notePreparationStarted()`, `noteOrderReadyForPickup()`", "`findTickets()`"],
      ["Kurye", "`setCourierAvailability()`, `noteDeliveryPickedUp()`, `noteDeliveryDelivered()`, `releaseDelivery()`", "`findMyDeliveries()`"],
    ],
    [1, 5, 3.5],
  ),
  ...table(
    "Kritik operasyonların ön ve son koşulları",
    ["Operasyon", "Ön koşullar", "Son koşullar"],
    [
      ["`createOrder`", "Müşteri var ve aktif; ürünler menüde; toplam ≥ minimum tutar.", "Kart yetkilendirildi; sipariş APPROVED, ticket AWAITING_ACCEPTANCE."],
      ["`cancelOrder`", "Sipariş APPROVED; ticket henüz kabul edilmemiş.", "Ticket CANCELLED, ödeme iade edildi, sipariş CANCELLED."],
      ["`acceptOrder`", "Ticket AWAITING_ACCEPTANCE; kullanıcı restoranın sahibi.", "Ticket ACCEPTED, hazır olma saati kaydedildi; teslimat oluştu, varsa kurye atandı."],
      ["`declineOrder`", "Ticket AWAITING_ACCEPTANCE; kullanıcı restoranın sahibi.", "Ticket DECLINED; ödeme iade edildi; sipariş CANCELLED ve ret nedeni saklandı."],
      ["`releaseDelivery`", "Teslimat bu kuryeye atanmış ve henüz teslim alınmamış.", "Kurye molada; teslimat WAITING_FOR_COURIER ya da başka kuryeye atandı."],
    ],
    [1.4, 3.6, 4],
  ),
  h2("3.3 Servis ayrıştırması"),
  p(
    "Ayrıştırma **iş yeteneğine göre** yapılmıştır. Her servis kendi verisinin sahibidir ve başka bir servisin veritabanına erişmez. Başka servise ait veriye ihtiyaç duyan servis, o verinin bir kopyasını (replica) event’lerle güncel tutar: örneğin Order, sipariş anında Restaurant’ı çağırmak yerine menünün kopyasını `RestaurantCreated` ve `MenuRevised` event’leriyle tutar; böylece Restaurant kapalıyken de sipariş verilebilir.",
  ),
  ...table(
    "Servisler ve sahip oldukları veri",
    ["Servis", "Sorumluluk", "Sahip olduğu veri"],
    [
      ["auth", "Kayıt, giriş, JWT üretme ve doğrulama", "User"],
      ["consumer", "Müşteri profili, “sipariş verebilir mi?” kontrolü", "Consumer"],
      ["restaurant", "Restoran ve menü yönetimi (Redis önbellekli)", "Restaurant, MenuItem"],
      ["order", "Sipariş oluşturma/iptal, saga orkestratörü", "Order, saga durumu, menü kopyası"],
      ["kitchen", "Ticket yaşam döngüsü (kabul, ret, hazırlık)", "Ticket, restoran sahipliği kopyası"],
      ["accounting", "Kart yetkilendirme simülasyonu ve iadesi", "Payment"],
      ["delivery", "Kurye yönetimi, teslimat atama ve takibi", "Courier, Delivery, adres kopyaları"],
      ["order-history", "Müşterinin sipariş geçmişi (CQRS okuma modeli)", "Sipariş görünümü (MongoDB)"],
    ],
    [1.3, 4.5, 3.2],
  ),
];

// ---------------------------------------------------------------- 4. Tasarım modeli
const s4 = [
  h1("4. Tasarım Modeli", false),
  h2("4.1 Aggregate’ler ve servis içi yapı"),
  p(
    "Her servis aynı katmanlı yapıyı izler: `api.py` HTTP uçlarını tanımlar, `service.py` iş akışını ve transaction sınırını yönetir, `domain.py` ve `models.py` aggregate’leri ve iş kurallarını içerir, `handlers.py` ise Kafka’dan gelen komut ve event’lerin giriş noktasıdır. Durum makineleri `domain.py`’de saf Python geçiş tabloları olarak tanımlanır; bu sayede iş kuralları veritabanı olmadan test edilir.",
  ),
  p(
    "Aggregate’ler kitabın Bölüm 5’teki kurallarına göre tasarlanmıştır: aggregate’ler birbirine nesne referansıyla değil kimlikle (ör. `restaurant_id`) bağlanır, bir transaction yalnızca bir aggregate’i değiştirir ve her durum değişikliği aynı transaction’da bir domain event yayınlar. Şekil 3 ve Şekil 4 en çok iş kuralı taşıyan iki servisin tasarımını gösterir; Kitchen, Accounting, Restaurant/Consumer/Auth, Order History ve ortak kütüphanenin (chassis) diyagramları `docs/uml/png/` altındadır.",
  ),
  ...figure("design-order", "Order servisi: Order aggregate’i, menü kopyası ve saga çerçevesi", 10, 15.5),
  ...figure("design-delivery", "Delivery servisi: Delivery ve Courier aggregate’leri, kurye atama", 12, 11.5),
  h2("4.2 Durum makineleri ve semantic lock"),
  p(
    "Sagalar ACID değil ACD özelliği taşır; izolasyon eksikliği kitabın önerdiği **semantic lock** karşı önlemiyle giderilir. İptal sürerken sipariş ve ticket `CANCEL_PENDING` durumunda kilitlidir: bu sırada restoran siparişi kabul edemez ya da reddedemez (409). Ticket’ı değiştiren her işlem satırı `SELECT … FOR UPDATE` ile kilitler; böylece kabul ile iptal aynı anda gelirse yalnızca biri kazanır.",
  ),
  ...figurePair("state-order", "state-ticket", "Order (solda) ve Ticket (sağda) durum makineleri", 12.5),
  ...figurePair("state-delivery", "state-payment", "Delivery (solda) ve Payment (sağda) durum makineleri", 8.5),
  h2("4.3 Mesajlaşma"),
  p(
    "Üç tür mesaj vardır: **event** (bir şey oldu, yayınlayan kimin dinlediğini bilmez), **komut** (saga orkestratörü bir servisten iş ister) ve **cevap** (komutun SUCCESS/FAILURE sonucu). Bütün mesajlar ortak bir zarf (envelope) taşır: `message_id`, `type`, `kind`, `source`, `occurred_at`, `payload` ve sagalar için `saga_id`, `reply_to`, `outcome`. Kafka mesaj anahtarı aggregate kimliğidir; aynı siparişe ait mesajlar aynı partition’a düşer ve sırayla işlenir.",
  ),
  ...table(
    "Kafka topic’leri",
    ["Topic", "İçerik", "Yazan"],
    [
      ["`auth.events`, `restaurant.events`", "`UserRegistered`; `RestaurantCreated`, `MenuRevised`", "auth, restaurant"],
      ["`order.events`", "`OrderCreated`, `OrderApproved`, `OrderRejected`, `OrderCancelled`", "order"],
      ["`kitchen.events`", "`TicketAccepted`, `TicketDeclined`, `TicketPreparationStarted`, `TicketReadyForPickup`", "kitchen"],
      ["`delivery.events`", "`DeliveryScheduled`, `CourierAssigned`, `CourierReleased`, `DeliveryPickedUp`, `DeliveryDelivered`", "delivery"],
      ["`*.commands`", "consumer, kitchen ve accounting komutları", "order (saga)"],
      ["`order.saga-replies`", "Bütün komutların cevapları", "katılımcılar"],
      ["`dead-letters`", "İşlenemeyen mesajlar (orijinal bayt + hata header’ları)", "bütün consumer’lar"],
    ],
    [2.4, 5, 1.6],
  ),
  p(
    "**Transactional outbox ve idempotent consumer.** Bir servis veriyi değiştirdiğinde göndereceği mesajı aynı veritabanı transaction’ında `outbox` tablosuna yazar; böylece “veri yazıldı ama mesaj kayboldu” durumu oluşamaz. Polling publisher yayınlanmamış satırları 0,5 sn aralıkla okuyup Kafka’ya gönderir (`acks=all`, idempotent producer). Bir servisin birden fazla kopyası çalışırken yalnızca bir kopya yayın yapar: lider, Postgres advisory lock ile seçilir. Alıcı taraf mesajın kimliğini işin kendisiyle aynı transaction’da `processed_messages` tablosuna yazar ve Kafka offset’ini ancak commit’ten sonra onaylar. En az bir kez teslim ile tekrarların atlanması birlikte, etkin olarak tam bir kez işleme sağlar. Geçici hatalar (veritabanı erişilemiyor) beklemeyle süresiz yeniden denenir; kalıcı hatalar üç denemeden sonra `dead-letters` topic’ine yazılır, servis çalışmaya devam eder.",
  ),
  ...figure("seq-outbox-consumer", "Transactional outbox ve idempotent consumer akışı", 16, 12),
  h2("4.4 Sagalar"),
  p(
    "Servisler arası işlemler, Order servisindeki küçük bir saga çerçevesiyle tanımlanan üç **orkestrasyon tabanlı** sagayla yürür. Her saga bir adım listesidir: adım bir komut ya da yerel işlem, gerekiyorsa bir compensation taşır. Saga durumu `saga_instances` tablosunda kalıcıdır; sipariş durumu, saga durumu ve gönderilen komut aynı transaction’da yazılır. Her komut için 30 saniyelik bir son tarih tutulur; zaman aşımında adımın politikasına göre komut yeniden gönderilir (katılımcılar idempotent) ya da saga geri sarılır.",
  ),
  ...table(
    "Create Order Saga",
    ["#", "Servis", "İşlem", "Compensation", "Tür"],
    [
      ["1", "order", "Sipariş APPROVAL_PENDING", "Sipariş REJECTED", "compensatable"],
      ["2", "consumer", "`VerifyConsumer`", "–", "salt okuma"],
      ["3", "kitchen", "`CreateTicket` → CREATE_PENDING", "`RejectTicket`", "compensatable"],
      ["4", "accounting", "`AuthorizeCard`", "`ReverseAuthorization`", "pivot"],
      ["5", "kitchen", "`ApproveTicket` → AWAITING_ACCEPTANCE", "–", "retriable"],
      ["6", "order", "Sipariş APPROVED", "–", "retriable"],
    ],
    [0.4, 1.2, 3.4, 2.3, 1.6],
  ),
  ...figure("seq-create-order", "Create Order Saga: mutlu yol ve kart reddinde compensation", 14, 14),
  p(
    "**Cancel Order Saga** müşterinin kabul öncesi iptalini yürütür. Adımlar: sipariş `CANCEL_PENDING` (compensatable; geri alınırsa APPROVED), `BeginCancelTicket` (pivot; ticket kabul edilmişse FAILURE), `ReverseAuthorization`, `ConfirmCancelTicket` ve sipariş `CANCELLED` (retriable). Pivot başarısız olursa iptal reddedilir ve sipariş `APPROVED` durumuna döner (geç kalmış iptal, S6). Akışın diyagramı `docs/uml/png/seq-cancel-order.png` dosyasındadır.",
  ),
  p(
    "**Decline Order Saga** restoranın reddini yürütür. Kitchen ticket’ı `DECLINED` yapıp `TicketDeclined` yayınlar; Order bu event’i kendi consumer group’unda (`order-kitchen-events`) dinler, siparişi kilitler, ödemeyi iade ettirir ve siparişi ret nedeniyle `CANCELLED` yapar. Müşterinin iptaliyle yarış üç durumda ele alınmıştır: iptal ticket’a önce ulaştıysa ret 409 alır; ret önce geldiyse iptal komutları “geri alınacak bir şey yok” diyerek başarılı döner; `TicketDeclined` sipariş henüz onaylanmadan gelirse mesaj geçici hata olarak beklemeyle yeniden denenir. Bu bekleme saga cevaplarını bloklamasın diye `kitchen.events` ayrı bir consumer group’ta okunur.",
  ),
  ...figure("seq-decline-order", "Decline Order Saga ve müşterinin iptaliyle yarış", 16, 11),
  p(
    "**Kuryenin teslimatı bırakması** bir saga gerektirmez, çünkü tek bir servisin (Delivery) verisini değiştirir. Teslimat tek transaction’da `WAITING_FOR_COURIER` durumuna döner, kurye molaya geçer ve teslimat hemen en uzun süredir boşta olan müsait kuryeye atanır. Bütün atamalar tek bir advisory lock ile sıraya sokulur (bkz. 6.3). Akışın diyagramı `docs/uml/png/seq-courier-release.png` dosyasındadır.",
  ),
  h2("4.5 CQRS: Order History okuma modeli"),
  p(
    "Müşterinin gördüğü sipariş durumu birden fazla servisin verisinden oluşur (sipariş, mutfak, teslimat); bu bilgi tek bir servise sorulamaz. Order History servisi bu üç servisin event’lerini dinleyerek MongoDB’de sipariş başına tek bir doküman tutar. Event’ler farklı topic’lerden geldiği için sıraları karışabilir; bu yüzden her kaynağın ilerlemesi ayrı bir sıra numarasında (`orderRank`, `ticketRank`, `deliveryRank`) tutulur ve yalnızca `$max` ile artar. Gösterilen durum, ulaşılan en ileri aşamadan okuma anında hesaplanır. Tek istisna kuryenin bırakmasıdır: `CourierReleased` teslimat sırasını `$min` ile geri indirir; teslimat event’leri aynı topic ve anahtarla sıralı geldiği için bu güvenlidir.",
  ),
  p(
    "İdempotency, tek doküman atomikliğiyle sağlanır: işlenen mesaj kimlikleri dokümanın `applied` alanındadır ve her event `applied ≠ messageId` filtreli tek bir `update_one` ile uygulanır. Domain event topic’leri süresiz saklandığı için okuma modeli `make rebuild-order-history` ile Kafka’dan baştan kurulabilir (ölçüm: 126 event yaklaşık 5 saniyede yeniden işlendi, sonuç öncekiyle birebir aynı).",
  ),
];

// ---------------------------------------------------------------- 5. Mimari tasarım
const s5 = [
  h1("5. Mimari Tasarım", false),
  h2("5.1 Bileşenler"),
  p(
    "Tarayıcıdan gelen bütün istekler Traefik’e ulaşır. Traefik `/api/<servis>` önekine göre isteği ilgili servise, diğer yolları arayüze (nginx) yönlendirir. Servisler yalnızca kendi veritabanlarına ve Kafka’ya bağlıdır; birbirlerini doğrudan çağırmazlar.",
  ),
  ...figure("component", "Bileşen diyagramı", 16, 11),
  h2("5.2 Seçilen bileşenler ve gerekçeleri"),
  ...table(
    "Başlıca mimari kararlar",
    ["Konu", "Seçim", "Alternatif", "Gerekçe"],
    [
      ["Dil ve çerçeve", "Python + FastAPI", "Java/Spring Boot", "Hızlı geliştirme; servis iskeleti ve arayüz için hazır bir şablon (bkz. 5.6)."],
      ["Mesaj aracısı", "Kafka (KRaft)", "RabbitMQ", "Event’ler kalıcı log’da durur: okuma modeli ve kopyalar baştan kurulabilir (replay); partition ile ölçekleme."],
      ["Outbox taşıma", "Polling publisher", "Debezium CDC", "Ek bileşen ve replikasyon ayarı gerektirmez; gecikmesi tartışma bölümünde."],
      ["Saga türü", "Orkestrasyon", "Koreografi", "Akış tek yerde görülür ve test edilir; servisler arasında döngüsel bağımlılık oluşmaz."],
      ["API gateway", "Traefik", "Kendi gateway’imiz, Zuul", "Kod yerine konfigürasyon: yönlendirme, ForwardAuth, rate limit, retry hazır."],
      ["Servis keşfi", "Docker provider", "Consul", "Platformun sağladığı server-side discovery; kayıt kodu ve ek bileşen gerekmez."],
      ["Kimlik doğrulama", "Ayrı auth servisi + ForwardAuth", "Her servisin JWT doğrulaması", "Access token deseni: doğrulama gateway’de merkezi, servisler kullanıcıyı header’dan alır."],
      ["Veritabanı", "Servis başına ayrı DB (tek Postgres sunucusu)", "Servis başına sunucu", "Mantıksal izolasyon; makinenin sınırlı belleğine uygun."],
      ["Okuma modeli", "MongoDB", "PostgreSQL", "Birleşik görünüm doğal olarak tek doküman; polyglot persistence."],
      ["Önbellek", "Redis (cache-aside)", "Önbellek yok", "En sık okunan veri restoran ve menü listesi."],
    ],
    [1.4, 1.9, 1.6, 4.1],
  ),
  h2("5.3 Uygulanan desenler"),
  ...table(
    "Kitaptaki desenler ve projedeki karşılıkları",
    ["Desen", "Projedeki karşılığı"],
    [
      ["Decompose by business capability, Database per service", "8 servis, her biri kendi veritabanıyla (3.3)"],
      ["Messaging, Transactional outbox, Polling publisher", "`fd_common.messaging`: outbox tablosu ve lider seçimli publisher (4.3)"],
      ["Idempotent consumer", "`processed_messages` / Mongo’da `applied` alanı"],
      ["Saga (orkestrasyon), Semantic lock", "Create, Cancel, Decline Order sagaları; `CANCEL_PENDING` durumları (4.2, 4.4)"],
      ["Aggregate, Domain event", "Order, Ticket, Payment, Delivery, Courier, Restaurant, Consumer, User"],
      ["CQRS", "Order History okuma modeli (4.5)"],
      ["API gateway, Access token", "Traefik + ForwardAuth (`/api/auth/verify`)"],
      ["Server-side discovery, 3rd party registration", "Traefik Docker provider, compose etiketleri"],
      ["Microservice chassis, Externalized configuration", "`fd_common` kütüphanesi; ortam değişkenleriyle ayar"],
      ["Health check API, Log aggregation, Distributed tracing, Application metrics", "`/health/live`, `/health/ready`; JSON log; OpenTelemetry + Jaeger; Prometheus + Grafana"],
      ["Dead letter channel, Retry, Rate limiting", "`dead-letters` topic; consumer ve gateway retry; login için dakikada 10 istek"],
      ["Deploy a service as a container", "Her servis için Docker imajı, Docker Compose"],
    ],
    [4, 5],
  ),
  h2("5.4 Güvenlik"),
  p(
    "Kayıt ve giriş auth servisindedir; parolalar Argon2id ile özetlenir, giriş başarılıysa rol bilgisini içeren bir JWT döner. Traefik her istekte ForwardAuth ile `auth/verify` ucunu çağırır: token geçerliyse isteğe `X-User-Id` ve `X-User-Role` header’larını ekler, geçersizse 401 döner, token yoksa isteği anonim geçirir. İstemcinin kendisi gönderdiği bu header’lar her durumda silinir (header sahteciliği testle doğrulanmıştır). Hangi ucun giriş ve hangi rolü istediğine servis karar verir (`require_roles`). Kart numarasının yalnızca son dört hanesi saklanır; giriş ucu IP başına dakikada 10 istekle sınırlıdır.",
  ),
  h2("5.5 Dayanıklılık, ölçeklenebilirlik ve gözlemlenebilirlik"),
  ...bullets([
    "**Servis kesintisi:** Bir servis kapalıyken mesajlar Kafka’da bekler; servis geri geldiğinde saga kaldığı yerden devam eder (S8). Gateway, 1 sn bağlantı zaman aşımı, 4 denemelik retry ve 2 sn aralıklı aktif health check ile kapanan kopyayı havuzdan hemen çıkarır.",
    "**Ölçekleme:** Servisler durumsuzdur; `docker compose up --scale order=2` ile kopya eklenir, Kafka partition’ları kopyalar arasında paylaştırılır. Tek kopyada çalışması gereken işler (outbox yayını, saga zaman aşımı bekçisi, kurye ataması) Postgres advisory lock ile korunur.",
    "**İzleme:** Bir siparişin trace’i gateway’den başlayıp HTTP ve Kafka üzerinden (trace bağlamı mesaj header’ında taşınır) bütün servislerden geçer ve Jaeger’da tek trace olarak görünür. Loglar JSON’dur ve `request_id`, `trace_id` taşır. Prometheus, servislerin ve Traefik’in metriklerini toplar; Grafana’da hazır bir pano vardır.",
  ]),
  h2("5.6 Dağıtım ve şablon kullanımı"),
  p(
    "Sistem tek bir Docker Compose projesi olarak çalışır: 8 servis, arayüz ve altyapı bileşenleri aynı ağdadır; servislere bellek sınırı (192 MB) konmuştur ve bütün yığın sınırlı bir geliştirme makinesinde çalışacak şekilde ayarlanmıştır. `make up` yığını kurar ve sağlık kontrollerini bekler, `make seed` demo verisi yükler.",
  ),
  ...figure("deployment", "Dağıtım diyagramı (Docker Compose)", 16, 10),
  p(
    "Servis iskeleti ve arayüz, MIT lisanslı `full-stack-fastapi-template` projesinden uyarlanmıştır. Şablon tek bir backend’den oluşan bir monolit olduğu için olduğu gibi kullanılmamış; kitabın _microservice chassis_ desenine uygun olarak ortak parçaları (konfigürasyon yapısı, Alembic, Dockerfile adımları, arayüzün iskeleti ve bileşen kütüphanesi) seçilerek alınmıştır. Servislerin iş mantığı, mesajlaşma altyapısı, saga çerçevesi, CQRS projeksiyonu ve arayüzün bütün ekranları bu proje için yazılmıştır. Kaynak gösterimi README ve `THIRD_PARTY_NOTICES.md` dosyalarındadır.",
  ),
];

// ---------------------------------------------------------------- 6. Değerlendirme
const s6 = [
  h1("6. Değerlendirme ve Tartışma", false),
  h2("6.1 Doğrulama"),
  p(
    "Bütün kullanıcı hikâyeleri ve senaryolar gerçekleştirilmiştir. Çözüm dört katmanda otomatik olarak test edilir; testler GitHub Actions iş akışında lint, birim ve uçtan uca aşamalar halinde tanımlıdır.",
  ),
  ...table(
    "Test katmanları",
    ["Katman", "Sayı", "Kapsam"],
    [
      ["Birim ve servis testleri (pytest)", "277", "Durum makineleri, saga adımları ve compensation’lar, consumer idempotency ve DLQ, servis API’leri gerçek Postgres, Kafka ve MongoDB ile; yarış testleri"],
      ["Arayüz birim testleri (Vitest)", "40", "Sepet, biçimleme, form doğrulama, API istemcisi"],
      ["Uçtan uca API testleri", "12", "Mutlu yol, kart reddi, iptal, geç iptal, iptal–kabul yarışı, restoranın reddi, kuryenin bırakması, Idempotency-Key, yetki ve header sahteciliği, CQRS"],
      ["Uçtan uca arayüz testleri (Playwright)", "3", "Üç rolün bir siparişi arayüzden teslim etmesi; ret ve bırakma akışları"],
    ],
    [2.4, 0.6, 6],
  ),
  p(
    "Otomatik teste girmeyen dayanıklılık senaryoları (saga zaman aşımı, servis kesintisi, `--scale` ile kopya durdurma, dead letter topic, rate limit) elle doğrulanmıştır. Ölçümlere göre bir sipariş yaklaşık **1,9 saniyede** APPROVED olur; bu sürenin çoğu dört komut–cevap turunda outbox’un 0,5 saniyelik okuma aralığından gelir.",
  ),
  h2("6.2 Ödünleşimler"),
  ...bullets([
    "**Eventual consistency:** Müşteri siparişin onayını ve okuma modelindeki değişiklikleri hemen değil, birkaç yüz milisaniye sonra görür. Karşılığında sipariş listesi tek sorguyla döner ve Order, Kitchen ya da Delivery kapalıyken de okunabilir.",
    "**Senkron çağrı yok:** Dayanıklılık artar, ancak veri kopyaları ve event şemaları yönetilmelidir; yeni bir restoran ya da menü değişikliği sipariş tarafında kısa bir gecikmeyle görünür.",
    "**Orkestrasyon:** Akış merkezi ve anlaşılırdır, ancak Order servisi daha fazla sorumluluk taşır.",
    "**Polling publisher:** Basittir, ancak saga süresinin çoğu okuma aralığından gelir. Aralığı kısaltmak veritabanı yükünü artırır; CDC (Debezium) bu gecikmeyi kaldırır.",
    "**Tek atama kilidi:** Kurye atamasının doğruluğu için bütün atamalar sıraya girer; binlerce kuryede bölge bazlı kilit gerekir.",
    "**Saga zaman aşımı (30 sn):** Kısa tutulursa yavaş ama sağlam bir katılımcının işi boşuna geri sarılır, uzun tutulursa müşteri daha uzun bekler.",
    "**Altyapı:** Tek Postgres sunucusu ve tek düğümlü Kafka geliştirme için yeterlidir; üretimde tek hata noktasıdır (en az 3 broker ve replikasyon gerekir).",
  ]),
  h2("6.3 Karşılaşılan önemli sorunlar"),
  ...table(
    "Karşılaşılan önemli sorunlar ve çözümleri",
    ["Sorun", "Çözüm"],
    [
      ["Farklı topic’lerden gelen event’ler okuma modelinde sırasız gelebiliyor; “son gelen event’e göre durum” geriye gidebiliyordu.", "Sipariş, ticket ve teslimat ilerlemesi ayrı sıra numaralarında tutuldu, yalnızca `$max` ile arttırıldı (4.5)."],
      ["`FOR UPDATE SKIP LOCKED` ile kurye müsait olurken aynı anda açılan teslimat atanmadan kalabiliyordu (yarış testi 50 denemede 2 kez yakaladı).", "Bütün atamalar tek bir transaction düzeyinde advisory lock ile sıraya sokuldu; test 50/50 geçti."],
      ["Zaman aşımında geri sarılırken asıl komut hiç uygulanmamışsa `RejectTicket` FAILURE dönüyor, saga FAILED olup sipariş takılıyordu.", "Compensation’lar “geri alınacak bir şey yoksa başarılı” kuralına bağlandı."],
      ["Aynı Idempotency-Key ile eşzamanlı iki istekte unique ihlali commit’te değil flush’ta oluşuyor, ikinci istek 500 alıyordu.", "Hata yakalama flush, outbox ve commit’i birlikte kapsadı; kazanan sipariş 200 ile döner."],
      ["Bir order kopyası durdurulunca istekler 15 sn askıda kaldı, biri 504 döndü: kapanan kopyanın IP’si cevapsız kalıyordu.", "Gateway’de 1 sn bağlantı zaman aşımı, retry ve aktif health check; 3 koşuda 0 hata."],
      ["Servis yeniden başlarken `/api/...` istekleri arayüzün yönlendiricisine düşüp yanıltıcı bir 405 HTML cevabı alıyordu.", "Arayüz yönlendiricisinden `/api` dışlandı; kesintide gateway 404 döner, arayüz “servise ulaşılamıyor” gösterir."],
      ["Restoranın reddi, sipariş onayının işlenmesinden önce gelebiliyor; aynı consumer’da beklemek saga cevaplarını bloklardı.", "`kitchen.events` Order’da ayrı consumer group’ta okunur; ret, sipariş onaylanana kadar beklemeyle yeniden denenir."],
    ],
    [4.5, 4.5],
  ),
  h2("6.4 İyileştirme önerileri"),
  ...bullets([
    "**Altyapı ve dağıtım:** Kubernetes ile dağıtım ve service mesh; servis başına veritabanı sunucusu, Kafka kümesi ve Mongo replica set; HTTPS; merkezi log toplama (Loki/ELK) ve alarm kuralları.",
    "**Mesajlaşma:** Polling yerine Debezium CDC; versiyonlu event şemaları ve tüketici odaklı contract testleri (ör. Pact); partition bazında paralel işleme; DLQ için yeniden işleme aracı ve alarm; restoran event’leri ile saga cevaplarının da ayrı consumer group’lara ayrılması.",
    "**Veri modeli:** Event sourcing (Böl. 6); okuma modelinin servisi durdurmadan yeniden kurulması; arayüzde polling yerine Server-Sent Events.",
    "**İş kuralları:** Revise Order sagası (kabul öncesi adet değişikliği ve yeniden yetkilendirme); restoranın hiç cevap vermediği siparişlerin zaman aşımıyla otomatik reddi; konuma ve bölgeye göre kurye ataması; menüde optimistic locking.",
    "**Güvenlik:** Refresh token ve token iptali; HS256 yerine RS256 + JWKS; token’ın httpOnly cookie’de tutulması; altyapı arayüzlerinin yalnızca yerel adrese açılması; gerçek ödemede kart yerine sağlayıcı token’ı.",
    "**Test ve işletim:** Otomatik chaos testleri; FAILED sagalar için yeniden deneme aracı ve metrik.",
  ]),
  h2("6.5 Sonuç"),
  p(
    "Proje, ödevin beklediği en az beş servisin ötesinde sekiz servisle, mikroservis mimarisinin temel sorunlarını (dağıtık veri, servisler arası tutarlılık, mesaj güvenilirliği, birleşik sorgular, kimlik doğrulama, gözlemlenebilirlik) kitaptaki desenlerle çözen, uçtan uca çalışan bir sistem ortaya koymuştur. En önemli kazanım, tutarlılığın veritabanı transaction’ları yerine saga, semantic lock, outbox ve idempotent consumer desenlerinin birlikte kullanılmasıyla sağlanabildiğini ve bunların yarış koşullarına karşı nasıl test edileceğini uygulamalı olarak görmektir.",
  ),
  h2("Kaynaklar"),
  ...bullets([
    "Richardson, C. (2019). _Microservices Patterns: With Examples in Java_. Manning Publications.",
    "FTGO örnek uygulaması: github.com/microservices-patterns/ftgo-application",
    "Full Stack FastAPI Template (MIT lisansı): github.com/fastapi/full-stack-fastapi-template",
    "Mikroservis örnek projesi: github.com/mudigal-technologies/microservices-sample",
    "Apache Kafka, Traefik, OpenTelemetry ve PlantUML resmî belgeleri.",
  ]),
];

// ---------------------------------------------------------------- document
const doc = new d.Document({
  creator: "[Ad Soyad]",
  title: "Food Delivery App – Proje Raporu",
  features: { updateFields: true },
  styles: {
    default: { document: { run: { font: FONT, size: 22 } } },
    paragraphStyles: [
      {
        id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 32, bold: true, color: "1F3864" },
        paragraph: { spacing: { before: 360, after: 200 }, keepNext: true, outlineLevel: 0 },
      },
      {
        id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: "2E5395" },
        paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 1 },
      },
      {
        id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 23, bold: true },
        paragraph: { spacing: { before: 180, after: 80 }, keepNext: true, outlineLevel: 2 },
      },
    ],
  },
  numbering: {
    config: [
      {
        reference: "bullets",
        levels: [
          {
            level: 0, format: d.LevelFormat.BULLET, text: "•", alignment: d.AlignmentType.LEFT,
            style: { paragraph: { indent: { left: 500, hanging: 260 } } },
          },
        ],
      },
    ],
  },
  sections: [
    {
      properties: { page: { margin: { top: 1418, bottom: 1418, left: 1418, right: 1418 } }, titlePage: true },
      footers: {
        default: new d.Footer({
          children: [
            new d.Paragraph({
              alignment: C,
              children: [new d.TextRun({ children: [d.PageNumber.CURRENT], size: 18 })],
            }),
          ],
        }),
        first: new d.Footer({ children: [new d.Paragraph({ children: [] })] }),
      },
      children: [...cover, ...toc, ...s1, ...s2, ...s3, ...s4, ...s5, ...s6],
    },
  ],
});

d.Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync(OUT, buf);
  console.log("written", OUT);
});
