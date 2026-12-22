# Domain Modeli ve Sistem Operasyonları

Kitabın Bölüm 2.2 yöntemi izlenir. Hikâyelerdeki **isimlerden** domain sınıfları, **fiillerden** sistem operasyonları çıkarılır.

## 1. Analiz domain modeli
Bu model tüm sistemin ortak sözlüğüdür. Tasarımda her servis bu modelin yalnızca kendi parçasına sahip olur (bkz. `services.md`).

```mermaid
classDiagram
    class User { id; email; role }
    class Consumer { id; name; active }
    class Restaurant { id; name; address; minimumOrderAmount }
    class MenuItem { id; name; price }
    class Order { id; state; deliveryAddress; total }
    class OrderLineItem { menuItemId; name; price; quantity }
    class Ticket { id; state; readyBy }
    class Payment { orderId; amount; cardLast4; state }
    class Courier { id; name; available }
    class Delivery { id; state; pickupAddress; deliveryAddress }

    User "1" -- "0..1" Consumer : müşteri profili
    User "1" -- "0..1" Restaurant : sahibi
    User "1" -- "0..1" Courier : kurye profili
    Restaurant "1" *-- "*" MenuItem
    Consumer "1" -- "*" Order : verir
    Order "*" -- "1" Restaurant : için
    Order "1" *-- "1..*" OrderLineItem
    Order "1" -- "1" Ticket : mutfaktaki karşılığı
    Order "1" -- "1" Payment : ödeme yetkisi
    Order "1" -- "0..1" Delivery : teslimatı
    Delivery "*" -- "0..1" Courier : atanır
```

## 2. Sistem operasyonları

**Komutlar (veriyi değiştirir)**

| Aktör | Hikâye | Operasyon |
|---|---|---|
| Hepsi | U1 | `register()`, `login()` |
| Müşteri | M2 | `createOrder()` |
| Müşteri | M4 | `cancelOrder()` |
| Restoran | R1 | `createRestaurant()` |
| Restoran | R2 | `reviseMenu()` |
| Restoran | R3 | `acceptOrder()` |
| Restoran | R4 | `notePreparationStarted()`, `noteOrderReadyForPickup()` |
| Restoran | R5 | `declineOrder()` |
| Kurye | K1 | `setCourierAvailability()` |
| Kurye | K3 | `noteDeliveryPickedUp()`, `noteDeliveryDelivered()` |
| Kurye | K4 | `releaseDelivery()` |

**Sorgular (veriyi okur)**

| Aktör | Hikâye | Operasyon |
|---|---|---|
| Müşteri | M1 | `findRestaurants()`, `getRestaurant()` |
| Müşteri | M3 | `findOrderHistory()`, `getOrderDetails()` |
| Restoran | R3, R4 | `findTickets()` |
| Kurye | K2 | `findMyDeliveries()` |

## 3. Kritik operasyonların tanımları

| `createOrder(consumerId, restaurantId, lineItems, deliveryAddress, card)` | |
|---|---|
| Döner | orderId |
| Ön koşullar | Müşteri var ve sipariş verebilir. Ürünler restoranın menüsünde var. Toplam ≥ minimum sipariş tutarı. |
| Son koşullar | Kart toplam tutar için yetkilendirildi. Sipariş APPROVED, ticket AWAITING_ACCEPTANCE durumunda. |

| `cancelOrder(orderId)` | |
|---|---|
| Ön koşullar | Sipariş APPROVED. Ticket henüz kabul edilmemiş (AWAITING_ACCEPTANCE). |
| Son koşullar | Ticket CANCELLED. Ödeme yetkisi geri alındı. Sipariş CANCELLED. |

| `acceptOrder(ticketId, readyBy)` | |
|---|---|
| Ön koşullar | Ticket AWAITING_ACCEPTANCE durumunda ve işlemi yapan kullanıcı restoranın sahibi. |
| Son koşullar | Ticket ACCEPTED, readyBy kaydedildi. Teslimat oluşturuldu, müsait kurye varsa atandı. |

| `noteDeliveryPickedUp(deliveryId)` | |
|---|---|
| Ön koşullar | Teslimat bu kuryeye atanmış. Ticket READY_FOR_PICKUP. |
| Son koşullar | Teslimat ve ticket PICKED_UP. |

| `noteDeliveryDelivered(deliveryId)` | |
|---|---|
| Ön koşullar | Teslimat PICKED_UP ve bu kuryeye atanmış. |
| Son koşullar | Teslimat DELIVERED. Kurye tekrar müsait; bekleyen teslimat varsa ona atandı. |
