# Mesajlaşma, Sagalar ve Durum Makineleri

## 1. Mesaj türleri (kitap, Bölüm 3)

| Tür | Ne zaman | Alıcı |
|---|---|---|
| **Event** | Bir şey oldu (`OrderApproved`). Yayınlayan, kimin dinlediğini bilmez. | İlgilenen tüm servisler (pub/sub) |
| **Komut** | Saga orkestratörü bir servisten iş ister (`CreateTicket`). | Tek bir servis |
| **Cevap** | Komutun sonucu: `SUCCESS` veya `FAILURE` (+ neden). | Order servisindeki saga orkestratörü |

Tüm mesajlar transactional outbox ile gönderilir. Her mesajın benzersiz bir `message_id`'si vardır; alıcılar aynı mesajı ikinci kez işlemez (idempotent consumer). Kafka mesaj anahtarı aggregate id'sidir, böylece aynı siparişe ait mesajlar sırayla işlenir.

## 2. Kafka topic'leri

| Topic | İçerik | Yazan |
|---|---|---|
| `auth.events` | `UserRegistered` | auth |
| `restaurant.events` | `RestaurantCreated`, `MenuRevised` | restaurant |
| `order.events` | `OrderCreated`, `OrderApproved`, `OrderRejected`, `OrderCancelled` | order |
| `kitchen.events` | `TicketAccepted`, `TicketDeclined`, `TicketPreparationStarted`, `TicketReadyForPickup` | kitchen |
| `delivery.events` | `DeliveryScheduled`, `CourierAssigned`, `CourierReleased`, `DeliveryPickedUp`, `DeliveryDelivered` | delivery |
| `consumer.commands` | `VerifyConsumer` | order (saga) |
| `kitchen.commands` | `CreateTicket`, `ApproveTicket`, `RejectTicket`, `BeginCancelTicket`, `ConfirmCancelTicket` | order (saga) |
| `accounting.commands` | `AuthorizeCard`, `ReverseAuthorization` | order (saga) |
| `order.saga-replies` | Tüm komutların cevapları | consumer, kitchen, accounting |
| `dead-letters` | İşlenemeyen mesajlar (orijinal bayt + `dlq.*` header'ları), §9 | tüm consumer'lar |

## 3. Create Order Saga (orkestrasyon)
Kitaptaki Tablo 4.1 ile aynıdır. Orkestratör Order servisindedir; kendi adımlarını (1 ve 6) yerel olarak yapar.

| # | Servis | İşlem | Compensation | Tür | Zaman aşımında |
|---|---|---|---|---|---|
| 1 | order | Siparişi `APPROVAL_PENDING` oluştur | `rejectOrder` → `REJECTED` | compensatable | – |
| 2 | consumer | `VerifyConsumer` | – | salt okuma | geri sar |
| 3 | kitchen | `CreateTicket` → `CREATE_PENDING` | `RejectTicket` → `CREATE_REJECTED` | compensatable | geri sar (bu adımdan) |
| 4 | accounting | `AuthorizeCard` | `ReverseAuthorization`* | **pivot** | geri sar (bu adımdan) |
| 5 | kitchen | `ApproveTicket` → `AWAITING_ACCEPTANCE` | – | retriable | komutu yeniden gönder |
| 6 | order | Siparişi `APPROVED` yap | – | retriable | – |

Hata durumunda tamamlanmış compensatable adımlar ters sırayla geri alınır. Örneğin 4. adımda kart reddedilirse: `RejectTicket` → sipariş `REJECTED`.

\* Pivot'tan sonraki adımlar başarısız olmadığından bu compensation normal akışta hiç çalışmaz. Yalnızca `AuthorizeCard`'ın kendisi zaman aşımına uğrarsa gönderilir.

**Zaman aşımı (Aşama 12).** Her komut gönderilirken saga'ya bir son tarih (`deadline_at`, varsayılan 30 sn) yazılır. Order'daki bekçi (`SagaTimeoutWatcher`) 5 sn'de bir süresi geçmiş sagaları bulur ve adımın politikasını uygular:
- **geri sar:** Komut belki işlenmiştir; bu yüzden geri sarma **zaman aşımına uğrayan adımdan** başlar. Neden `SAGA_TIMEOUT` olur.
- **yeniden gönder:** Katılımcılar iş seviyesinde idempotent olduğu için aynı komut tekrar gönderilir.

Compensation komutları her zaman yeniden gönderilir. Geç gelen cevap, saga artık başka bir cevap beklediği için yok sayılır.

Kart iadesi ve ticket reddi tamamlanmadan sipariş `REJECTED` olmaz. Örneğin accounting kapalıysa `ReverseAuthorization` da onu bekler: sipariş beklemede kalır, accounting gelince önce `AuthorizeCard`'ı sonra `ReverseAuthorization`'ı işler (aynı anahtar, aynı partition, sıra korunur), sipariş `REJECTED (SAGA_TIMEOUT)` olur. Uzak compensation'ı olmayan adımda (ör. consumer kapalı) sipariş ~30 sn'de reddedilir.

```mermaid
sequenceDiagram
    participant O as Order (orkestratör)
    participant C as Consumer
    participant K as Kitchen
    participant A as Accounting
    O->>O: Order APPROVAL_PENDING
    O->>C: VerifyConsumer
    C-->>O: SUCCESS
    O->>K: CreateTicket
    K-->>O: SUCCESS (ticketId)
    O->>A: AuthorizeCard
    A-->>O: SUCCESS / FAILURE
    alt kart onaylandı
        O->>K: ApproveTicket
        O->>O: Order APPROVED
    else kart reddedildi
        O->>K: RejectTicket
        O->>O: Order REJECTED
    end
```

## 4. Cancel Order Saga (orkestrasyon)
Sadece restoran kabul etmeden önce iptal edilebilir. Kitaptaki *semantic lock* karşı önlemi kullanılır: iptal sürerken sipariş `CANCEL_PENDING`, ticket da `CANCEL_PENDING` durumunda kilitlidir. Bu sırada restoran siparişi kabul edemez.

| # | Servis | İşlem | Compensation | Tür |
|---|---|---|---|---|
| 1 | order | Siparişi `CANCEL_PENDING` yap | Siparişi `APPROVED`'a geri al | compensatable |
| 2 | kitchen | `BeginCancelTicket` (ticket kabul edildiyse **başarısız**) | – | **pivot** |
| 3 | accounting | `ReverseAuthorization` | – | retriable |
| 4 | kitchen | `ConfirmCancelTicket` → `CANCELLED` | – | retriable |
| 5 | order | Siparişi `CANCELLED` yap | – | retriable |

Zaman aşımında bu saga'nın bütün komutları yeniden gönderilir. İptal müşteri isteğidir; sipariş `CANCEL_PENDING` kilidinde kalır ve katılımcı geri gelince tamamlanır.

### Decline Order Saga (restoranın reddi)
Restoran kabul etmeden önce siparişi bir nedenle reddedebilir (`POST /api/kitchen/tickets/{id}/decline`). Kitchen ticket'ı `DECLINED` yapar ve `TicketDeclined` yayınlar. Order bu event'i kendi consumer group'unda (`order-kitchen-events`) dinler ve bu sagayı başlatır:

| # | Servis | İşlem | Compensation | Tür |
|---|---|---|---|---|
| 1 | order | Siparişi `CANCEL_PENDING` yap, ret nedenini sakla (sagayı başlatan handler yapar) | – | – |
| 2 | accounting | `ReverseAuthorization` | – | retriable |
| 3 | order | Siparişi `CANCELLED` yap, `OrderCancelled` (declineReason) | – | retriable |

Ticket zaten `DECLINED` olduğu için hiçbir adım başarısız olamaz. Müşterinin iptaliyle yarış:
- Müşterinin Cancel Order Saga'sı ticket'a önce ulaştıysa ticket `CANCEL_PENDING`'dir; ret **409** alır.
- Ret önce geldiyse `BeginCancelTicket` / `ConfirmCancelTicket` `DECLINED` ticket için SUCCESS döner ("iptal edilecek bir şey yok"); müşterinin iptali `CANCELLED` ile biter. `TicketDeclined` Order'a ulaştığında sipariş `CANCEL_PENDING`/`CANCELLED` olduğu için atlanır.
- `TicketDeclined`, `ApproveTicketReply`'dan önce gelirse (sipariş hâlâ `APPROVAL_PENDING`) handler geçici hata fırlatır; mesaj beklemeyle yeniden denenir. Bu yüzden `kitchen.events` saga cevaplarından ayrı bir consumer'dadır: bekleme cevapları bloklamaz.

### Uygulama: saga çerçevesi
Üç saga da Order servisindeki küçük bir çerçeveyle tanımlanır (`services/order/src/order_service/saga/`). Her saga bir adım listesidir; adımda ileri yönde bir komut ya da yerel işlem, geri sarmada bir compensation komutu ya da yerel işlem bulunur. Saga durumu `saga_instances` tablosunda kalıcıdır (hangi adımda, hangi cevabı bekliyor, ileri mi geri mi gidiyor).

- Sipariş durumu, saga durumu ve gönderilen komut aynı transaction'da yazılır (outbox).
- Cevap gelince saga satırı kilitlenir. Beklenen cevap değilse (geç, tekrar ya da bilinmeyen saga) yok sayılır.
- FAILURE gelirse tamamlanmış adımlar ters sırayla geri sarılır. Pivot'tan sonraki bir adım ya da bir compensation başarısız olursa saga `FAILED` olur (elle müdahale).
- İptal isteği `202` döner; sonuç asenkrondur. İptal reddedilirse sipariş `APPROVED`'a döner ve nedeni `cancel_rejection_reason` alanında görünür.

### Komut ve cevap içerikleri

| Komut | Payload | Cevap (FAILURE nedeni) |
|---|---|---|
| `VerifyConsumer` | consumerId, orderId | `CONSUMER_NOT_FOUND` (profil yok), `CONSUMER_SUSPENDED` (askıda) |
| `CreateTicket` | orderId, restaurantId, lineItems (menuItemId, name, quantity) | `RESTAURANT_NOT_FOUND`. SUCCESS cevabı `ticketId` taşır (= orderId). |
| `ApproveTicket` / `RejectTicket` | orderId | `TICKET_NOT_FOUND`, `INVALID_TICKET_STATE` |
| `BeginCancelTicket` | orderId | `TICKET_ALREADY_ACCEPTED` (restoran kabul etmiş, pivot), `INVALID_TICKET_STATE` |
| `ConfirmCancelTicket` | orderId | `TICKET_NOT_FOUND`, `INVALID_TICKET_STATE` |
| `AuthorizeCard` | orderId, consumerId, amount, cardLast4 | `CARD_DECLINED` (sonu 0002 olan kart) |
| `ReverseAuthorization` | orderId | – (hiç başarısız olmaz) |

Ticket zaten komutun hedef durumundaysa (komut tekrar geldi) değişiklik yapılmaz, SUCCESS döner. Cevap türü `<Komut>Reply` olur (örn. `VerifyConsumerReply`), `outcome` SUCCESS/FAILURE, `saga_id` komuttakiyle aynıdır. Para alanları event'lerde ondalık metindir (`"125.50"`).

## 5. Event kataloğu

| Event | Önemli alanlar | Dinleyenler |
|---|---|---|
| `UserRegistered` | userId, role, name, email | consumer, delivery |
| `RestaurantCreated` | restaurantId, ownerUserId, name, address, minimumOrderAmount, menu | order, kitchen, delivery |
| `MenuRevised` | restaurantId, menu | order |
| `OrderCreated` | orderId, consumerId, restaurantId, restaurantName, lineItems, total, deliveryAddress | delivery (teslimat adresi), order-history |
| `OrderApproved` / `OrderRejected` / `OrderCancelled` | orderId, (reason), (declineReason: restoran reddettiyse) | order-history |
| `TicketAccepted` | orderId, restaurantId, readyBy | delivery, order-history |
| `TicketDeclined` | orderId, restaurantId, reason | order (Decline Order Saga) |
| `TicketPreparationStarted` | orderId | order-history |
| `TicketReadyForPickup` | orderId | delivery, order-history |
| `DeliveryScheduled` | deliveryId (= orderId), orderId, restaurantId | order-history |
| `CourierAssigned` | deliveryId, orderId, courierId, courierName | order-history |
| `CourierReleased` | deliveryId, orderId, courierId | order-history |
| `DeliveryPickedUp` | deliveryId, orderId, courierId | kitchen, order-history |
| `DeliveryDelivered` | deliveryId, orderId, courierId | order-history |

## 6. Durum makineleri

**Order**
```mermaid
stateDiagram-v2
    [*] --> APPROVAL_PENDING
    APPROVAL_PENDING --> APPROVED : saga başarılı
    APPROVAL_PENDING --> REJECTED : saga başarısız
    APPROVED --> CANCEL_PENDING : cancel ya da restoran reddi
    CANCEL_PENDING --> CANCELLED : iptal onaylandı
    CANCEL_PENDING --> APPROVED : iptal reddedildi
```

**Ticket**
```mermaid
stateDiagram-v2
    [*] --> CREATE_PENDING
    CREATE_PENDING --> AWAITING_ACCEPTANCE : ApproveTicket
    CREATE_PENDING --> CREATE_REJECTED : RejectTicket
    AWAITING_ACCEPTANCE --> ACCEPTED : restoran kabul etti
    AWAITING_ACCEPTANCE --> DECLINED : restoran reddetti
    AWAITING_ACCEPTANCE --> CANCEL_PENDING : BeginCancelTicket
    CANCEL_PENDING --> CANCELLED : ConfirmCancelTicket
    ACCEPTED --> PREPARING
    PREPARING --> READY_FOR_PICKUP
    READY_FOR_PICKUP --> PICKED_UP : DeliveryPickedUp
```

**Delivery**
```mermaid
stateDiagram-v2
    [*] --> WAITING_FOR_COURIER : TicketAccepted
    WAITING_FOR_COURIER --> COURIER_ASSIGNED : müsait kurye bulundu
    COURIER_ASSIGNED --> PICKED_UP : kurye teslim aldı (ticket hazırsa)
    COURIER_ASSIGNED --> WAITING_FOR_COURIER : kurye bıraktı (kurye molaya geçer)
    PICKED_UP --> DELIVERED : kurye teslim etti
```

## 7. Order History'de müşterinin gördüğü durum
Order History, birden fazla servisin event'lerini birleştirerek müşteriye tek bir durum gösterir. Bu bilgi tek bir servise sorulamaz; CQRS'in gerekçesi budur.

Event'ler farklı topic'lerden geldiği için sırası karışabilir (örn. `CourierAssigned`, `TicketPreparationStarted`'dan önce gelebilir). Bu yüzden view sipariş, ticket ve teslimat durumlarını ayrı alanlarda tutar. Gösterilen durum, ulaşılan **en ileri aşamaya** göre hesaplanır; geç gelen eski bir event durumu geri almaz.

| Ulaşılan aşama (event) | Gösterilen durum |
|---|---|
| `OrderCreated` | Onay bekliyor |
| `OrderApproved` | Restoranın onayı bekleniyor |
| `OrderRejected` | Reddedildi |
| `OrderCancelled` | İptal edildi (ret nedeni varsa: Restoran reddetti) |
| `TicketAccepted` | Restoran kabul etti (hazır olma saati) |
| `TicketPreparationStarted` | Hazırlanıyor |
| `TicketReadyForPickup` | Hazır, kurye alacak |
| `DeliveryPickedUp` | Yolda |
| `DeliveryDelivered` | Teslim edildi |

Kurye bilgisi (`DeliveryScheduled`, `CourierAssigned`) hazırlıkla paralel ilerlediği için ana duruma değil, ayrı bir "kurye" alanına yazılır (örn. "Kurye bekleniyor" / "Kurye: Ali"). `CourierReleased` teslimat sırasını `$min` ile yeniden "kurye bekleniyor"a indirir; teslimat event'leri aynı topic ve anahtarla (orderId) sıralı geldiği için bırakma her zaman sonraki atamadan önce işlenir.

**Uygulama (Aşama 10):** Okuma modeli MongoDB'deki `orders` koleksiyonudur (`_id` = orderId). Her kaynağın ilerlemesi ayrı bir sıra numarasıyla tutulur (`orderRank`, `ticketRank`, `deliveryRank`) ve yalnızca `$max` ile artar; durum adı ve Türkçe etiket okuma anında hesaplanır (`services/order_history/src/order_history_service/status.py`). Her event tek bir atomik `update_one` ile uygulanır; işlenen mesaj id'leri dokümanın `applied` alanında tutulur (idempotency, transaction gerekmez). Model `make rebuild-order-history` ile Kafka'daki event'lerden baştan kurulabilir.

## 8. İzleme ve metrikler (Aşama 11)

### Trace bağlamı mesajlarla nasıl taşınır

Her mesajın Kafka header'ları:

| Header | İçerik |
|---|---|
| `message_id`, `type`, `kind` | Zarftaki alanların kopyası. Mesajı açmadan yönlendirme ve izleme için. |
| `request_id` | Correlation id. Mesajı doğuran HTTP isteğinin `X-Request-ID`'si; loglarda aranır. |
| `traceparent` | W3C trace bağlamı (OpenTelemetry). Consumer span'i bu span'in çocuğu olur. |

Outbox'a yazılırken (`_enqueue`) kısa bir `"<Tür> send"` PRODUCER span'i açılır ve bağlamı header'lara yazılır. Polling publisher mesajı sonradan, ayrı bir döngüde gönderir; o anda isteğin bağlamı artık yoktur. Bağlam bu yüzden outbox satırında saklanır.

Consumer header'dan bağlamı çıkarır ve `"<Tür> process"` CONSUMER span'ini açar. Handler'ın SQL/Mongo çağrıları ve gönderdiği yeni mesajlar bu span'in altına girer.

Sonuç: bir sipariş isteği, saga'nın bütün komut/cevap turları ve ardından gelen event'ler Jaeger'da **tek bir trace** olarak görünür:

```
traefik POST → auth /verify → order POST /api/orders
  ├─ OrderCreated send   → order-history, delivery (process)
  └─ VerifyConsumer send → consumer → Reply → order → CreateTicket → kitchen → Reply → order
       → AuthorizeCard → accounting → Reply → order → ApproveTicket → kitchen → Reply → order
       → OrderApproved send → order-history (process)
```

Restoranın "kabul" ya da kuryenin "teslim aldım" isteği yeni bir trace başlatır ve kendi event zincirini taşır.

Örnekleme: her şey kaydedilir. Tek istisna, ebeveyni olmayan DB/Redis/Mongo çağrılarıdır; bunlar atılır (`DropOrphanClientSpans`). Outbox publisher'ın 0,5 sn'lik sorguları ve readiness ping'leri Jaeger'ı doldurmasın diye. Health ve `/metrics` istekleri de izlenmez.

### Loglar

Bir span içinde yazılan her JSON log satırında `trace_id` ve `span_id` vardır. Bir hatanın log satırından Jaeger'daki trace'e (`/trace/<trace_id>`) doğrudan geçilir.

### Metrikler (Prometheus)

Her servis kökte `/metrics` ucunu açar. Bu uç API önekinin dışında olduğu için gateway'den erişilemez. Prometheus 15 sn'de bir kazır; servisleri Docker DNS ile bulur (`dns_sd`), bu sayede `--scale` ile çalışan her kopya ayrı bir hedef olur.

| Metrik | Etiketler | Nerede |
|---|---|---|
| `http_requests_total` | service, method, route (şablon), status | `CorrelationIdMiddleware` |
| `http_request_duration_seconds` (histogram) | service, method, route | aynı |
| `messages_processed_total` | consumer, type, result (`ok` / `duplicate` / `dead_lettered` / `failed`) | `BaseMessageConsumer.handle` |
| `message_retries_total` | consumer, kind (`transient` / `permanent`) | aynı |
| `saga_timeouts_total` | saga, step, action (`compensate` / `retry`) | Order, `SagaTimeoutWatcher` |
| `outbox_published_total` | topic | `OutboxPublisher` |
| `traefik_service_requests_total` vb. | service, code | Traefik |

Grafana'daki "Food Delivery – Servisler" panosu otomatik yüklenir. Panellerde istek/sn, p95 gecikme, 4xx/5xx, endpoint dağılımı, Kafka mesajları, outbox yayını ve gateway trafiği bulunur.

## 9. Hata yönetimi ve dead letter topic (Aşama 12)

Consumer (`libs/common/src/fd_common/messaging/consumer.py`) iki tür hatayı ayırır:

| Hata | Örnek | Davranış |
|---|---|---|
| **Geçici** | DB/Mongo bağlantısı kopuk (`OperationalError`, `ConnectionFailure`, `OSError`) | Artan beklemeyle (0,5 → 10 sn) **süresiz** yeniden denenir. Partition bekler, mesaj kaybolmaz. `message_retries_total{kind="transient"}` |
| **Kalıcı** | Kod hatası, beklenmeyen veri (`KeyError`, `IntegrityError`) | 3 deneme, sonra `dead-letters`'a yazılır ve offset ilerler. `messages_processed_total{result="dead_lettered"}` |
| **Bozuk mesaj** | Zarf olarak çözülemeyen JSON | Doğrudan `dead-letters` |

DLQ mesajı orijinal baytları ve header'ları (`traceparent` dahil) taşır. Eklenen header'lar:

| Header | İçerik |
|---|---|
| `dlq.consumer` | Mesajı işleyemeyen consumer grubu |
| `dlq.topic`, `dlq.partition`, `dlq.offset` | Mesajın asıl yeri |
| `dlq.error` | Hata sınıfı ve mesajı (en fazla 500 karakter) |
| `dlq.failed_at` | Zaman |

Garanti: offset ancak mesaj işlendikten **ya da DLQ'ya yazıldıktan** sonra commit edilir. Kafka'ya yazılamıyorsa yazılana kadar denenir, yani mesaj hiçbir zaman sessizce kaybolmaz.

`make dlq` DLQ'daki mesajları gösterir. Yeniden işleme (replay) elle yapılır; otomatik değildir.

Bir consumer döngüsü çökerse servisin readiness'i (`consumers` kontrolü) başarısız olur.
