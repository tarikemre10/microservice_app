# Servisler

Ayrıştırma **iş yeteneğine göre** yapılır (kitap, Bölüm 2.2.2). Her servis kendi verisinin sahibidir; başka bir servisin veritabanına erişmez. Başka servise ait veriye ihtiyaç duyan servis, o verinin bir kopyasını (replica) event'lerle güncel tutar.

## 1. Servis listesi

| Servis | Sorumluluk | Sahip olduğu veri | Veritabanı |
|---|---|---|---|
| auth | Kayıt, giriş, JWT üretme/doğrulama | User (e-posta, parola hash, rol) | PostgreSQL |
| consumer | Müşteri profili, "müşteri sipariş verebilir mi?" kontrolü | Consumer | PostgreSQL |
| restaurant | Restoran ve menü yönetimi | Restaurant, MenuItem | PostgreSQL + Redis cache |
| order | Sipariş oluşturma/iptal, **saga orkestratörü** | Order, OrderLineItem, saga durumu, restoran menüsü kopyası | PostgreSQL |
| kitchen | Ticket yaşam döngüsü (mutfak) | Ticket, restoran sahipliği kopyası | PostgreSQL |
| accounting | Ödeme yetkilendirme simülasyonu | Payment | PostgreSQL |
| delivery | Kurye yönetimi, teslimat planlama ve takibi | Courier, Delivery, restoran adresi ve teslimat adresi kopyaları | PostgreSQL |
| order-history | Müşterinin sipariş geçmişi (CQRS okuma modeli) | OrderHistoryView | MongoDB |

## 2. Dış API'ler (Traefik üzerinden)
Tüm istekler `/api/...` ile gateway'den girer. Traefik her isteği ForwardAuth ile `auth/verify`'a doğrulatır: token geçerliyse `X-User-Id` / `X-User-Role` header'larını ekler, geçersizse 401 döner, token yoksa isteği anonim geçirir (istemcinin gönderdiği bu header'lar her durumda silinir). `auth/register`, `auth/login` ve restoran listeleme dışındaki tüm uçlar giriş ister; bunu ve rol kontrolünü her servis `fd_common.security` (`get_current_user`, `require_roles`) ile yapar.

| Servis | Uç | Rol | Operasyon |
|---|---|---|---|
| auth | `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me` | herkes | register, login |
| auth | `GET /api/auth/verify` | gateway (iç) | ForwardAuth doğrulaması |
| consumer | `GET /api/consumers/me` | müşteri | profil |
| restaurant | `GET /api/restaurants`, `GET /api/restaurants/{id}` | herkes | findRestaurants, getRestaurant (cache'li) |
| restaurant | `POST /api/restaurants`, `GET /api/restaurants/mine`, `PUT /api/restaurants/{id}/menu` | restoran | createRestaurant, reviseMenu |
| order | `POST /api/orders` (opsiyonel `Idempotency-Key` header'ı), `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel` | müşteri | createOrder, getOrder, cancelOrder |
| kitchen | `GET /api/kitchen/tickets` | restoran | findTickets |
| kitchen | `POST /api/kitchen/tickets/{id}/accept`, `.../preparing`, `.../ready` | restoran | acceptOrder, notePreparationStarted, noteOrderReadyForPickup |
| kitchen | `POST /api/kitchen/tickets/{id}/decline` (`reason`: OUT_OF_STOCK, TOO_BUSY, CLOSING, OTHER) | restoran | declineOrder |
| accounting | `GET /api/accounting/payments/{orderId}` | müşteri | ödeme durumu (bilgi amaçlı) |
| delivery | `GET /api/delivery/couriers/me`, `PUT /api/delivery/couriers/me/availability`, `GET /api/delivery/deliveries/mine` | kurye | profil ve elindeki teslimat, setCourierAvailability, findMyDeliveries |
| delivery | `POST /api/delivery/deliveries/{id}/pickup`, `.../deliver` | kurye | noteDeliveryPickedUp, noteDeliveryDelivered |
| delivery | `POST /api/delivery/deliveries/{id}/release` (teslim almadan önce) | kurye | releaseDelivery |
| order-history | `GET /api/order-history`, `GET /api/order-history/{orderId}` | müşteri | findOrderHistory, getOrderDetails |

## 3. İşbirlikleri
Servisler birbirine **senkron HTTP çağrısı yapmaz**. Tüm işbirliği Kafka üzerinden yürür (ayrıntılar `messaging.md`'de).

| Servis | Gönderdiği | Dinlediği |
|---|---|---|
| auth | `UserRegistered` | – |
| consumer | saga cevapları | `UserRegistered` (müşteri profili oluşturur), saga komutları |
| restaurant | `RestaurantCreated`, `MenuRevised` | – |
| order | `Order*` event'leri, saga komutları | `Restaurant*`/`Menu*` (menü kopyası), saga cevapları, `TicketDeclined` (Decline Order Saga, ayrı consumer group) |
| kitchen | `Ticket*` event'leri, saga cevapları | `RestaurantCreated` (sahiplik), `DeliveryPickedUp`, saga komutları |
| accounting | saga cevapları | saga komutları |
| delivery | `Delivery*` event'leri | `UserRegistered` (kurye profili), `RestaurantCreated` (alım adresi), `OrderCreated` (teslimat adresi), `TicketAccepted`, `TicketReadyForPickup` |
| order-history | – | `Order*`, `Ticket*`, `Delivery*` event'leri |

Servis bazında tasarım (sınıf) diyagramları:

| Servis | Diyagram |
|---|---|
| order | ![Order](uml/png/design-order.png) |
| kitchen | ![Kitchen](uml/png/design-kitchen.png) |
| accounting | ![Accounting](uml/png/design-accounting.png) |
| delivery | ![Delivery](uml/png/design-delivery.png) |
| restaurant, consumer, auth | ![Restaurant, consumer, auth](uml/png/design-restaurant-consumer.png) |
| order-history | ![Order History](uml/png/design-order-history.png) |

## 4. Altyapı bileşenleri

| Bileşen | Görev |
|---|---|
| Traefik | API gateway: yönlendirme, ForwardAuth, rate limit (genel + login), retry, aktif health check ile yük dengeleme; Docker üzerinden servis keşfi |
| Kafka (KRaft) + Kafka UI | Event ve komut mesajlaşması, mesaj akışının izlenmesi |
| PostgreSQL | Servis başına ayrı veritabanı |
| MongoDB | Order History okuma modeli |
| Redis | Restoran/menü cache |
| Jaeger | Dağıtık izleme (OpenTelemetry, OTLP/gRPC 4317) |
| Prometheus + Grafana | Metrikler: servislerin `/metrics` ucu ve Traefik kazınır, Grafana'da hazır pano |
| Frontend (React + nginx) | Müşteri, restoran ve kurye ekranları. Traefik'te `PathPrefix(/) && !PathPrefix(/api)`, öncelik 1: `/api/...` dışındaki her yol nginx'e gider (kapalı bir servisin isteği nginx'e düşmez, gateway 404 döner), nginx bilinmeyen yolları `index.html`'e düşürür (SPA). Arayüz ve API aynı adreste olduğu için CORS yok. |

Bileşen diyagramı:

![Components](uml/png/component.png)

Dağıtım (Docker Compose) diyagramı:

![Deployment](uml/png/deployment.png)
