# Gereksinimler

## 1. Konu tanımı
**Food Delivery App**, müşterilerin restoranlardan yemek siparişi verdiği, restoranların siparişleri hazırladığı ve kuryelerin teslim ettiği bir paket servis sistemidir. Sistem mikroservis mimarisiyle; her iş yeteneği ayrı bir servis, her servis kendi veritabanına sahip olacak şekilde tasarlanır. Model: *Microservices Patterns* (C. Richardson) kitabındaki FTGO (Food To Go) örneği, Bölüm 2.

## 2. Aktörler

| Aktör | Açıklama |
|---|---|
| Müşteri (Consumer) | Restoranları gezer, sipariş verir, siparişini izler ve gerekirse iptal eder. |
| Restoran (Restaurant) | Restoranını ve menüsünü yönetir, gelen siparişleri kabul edip hazırlar. |
| Kurye (Courier) | Müsaitliğini bildirir, kendisine atanan teslimatları teslim alıp teslim eder. |

## 3. Kullanıcı hikâyeleri

| Kod | Aktör | Hikâye |
|---|---|---|
| U1 | Hepsi | Rolümü seçerek kayıt olabilir ve giriş yapabilirim. |
| M1 | Müşteri | Restoranları ve menülerini görüntüleyebilirim. |
| M2 | Müşteri | Bir restorandan, adres ve kart bilgisi vererek sipariş verebilirim. |
| M3 | Müşteri | Siparişlerimin güncel durumunu ve geçmişini görebilirim. |
| M4 | Müşteri | Restoran kabul etmeden önce siparişimi iptal edebilirim. |
| R1 | Restoran | Restoranımı (ad, adres, minimum sipariş tutarı) oluşturabilirim. |
| R2 | Restoran | Menümü düzenleyebilirim (ürün ekle/çıkar, fiyat değiştir). |
| R3 | Restoran | Gelen siparişi, hazır olacağı saati belirterek kabul edebilirim. |
| R4 | Restoran | Siparişin hazırlanmaya başladığını ve hazır olduğunu bildirebilirim. |
| R5 | Restoran | Gelen siparişi, kabul etmeden önce bir nedenle (malzeme yok, çok yoğun, kapanıyor) reddedebilirim. |
| K1 | Kurye | Müsait / müsait değil durumumu değiştirebilirim. |
| K2 | Kurye | Bana atanan teslimatı ve alım/teslim adreslerini görebilirim. |
| K3 | Kurye | Siparişi restorandan teslim aldığımı ve müşteriye teslim ettiğimi bildirebilirim. |
| K4 | Kurye | Bana atanan teslimatı, teslim almadan önce bırakabilirim; teslimat başka bir kuryeye verilir. |

Use case diyagramı:

![Use cases](uml/png/use-case.png)

## 4. Senaryolar

**S1 – Başarılı sipariş (M2)**
```
Given  kayıtlı ve aktif bir müşteri
  And  menüsü olan bir restoran
  And  restoranın minimum tutarını karşılayan bir sepet
When   müşteri geçerli bir kartla sipariş verir
Then   sipariş APPROVAL_PENDING durumunda oluşturulur
  And  müşteri doğrulanır, mutfakta ticket oluşturulur, kart yetkilendirilir
  And  sipariş APPROVED, ticket AWAITING_ACCEPTANCE durumuna geçer
```

**S2 – Kart reddi (M2, compensation)**
```
Given  S1'deki koşullar
When   müşteri test red kartıyla (sonu 0002 ile biten kart, örn. 4000 0000 0000 0002) sipariş verir
Then   kart yetkilendirmesi başarısız olur
  And  ticket CREATE_REJECTED, sipariş REJECTED durumuna geçer
```

**S3 – Geçersiz sipariş (M2)**
```
Given  bir restoran
When   sepet minimum tutarın altındaysa ya da menüde olmayan ürün içeriyorsa
Then   sipariş oluşturulmaz, müşteriye hata döner (saga başlamaz)
```

**S4 – Siparişin kabulü (R3)**
```
Given  AWAITING_ACCEPTANCE durumunda bir ticket
When   restoran siparişi hazır olma saatiyle kabul eder
Then   ticket ACCEPTED durumuna geçer
  And  teslimat oluşturulur ve müsait bir kurye otomatik atanır
  And  müsait kurye yoksa teslimat, bir kurye müsait olana kadar bekler
```

**S5 – Sipariş iptali (M4)**
```
Given  APPROVED durumunda bir sipariş ve henüz kabul edilmemiş ticket'ı
When   müşteri siparişi iptal eder
Then   sipariş CANCEL_PENDING olur, ticket iptal edilir, ödeme yetkisi geri alınır
  And  sipariş CANCELLED durumuna geçer
```

**S6 – Geç kalmış iptal (M4)**
```
Given  restoranın kabul ettiği bir sipariş
When   müşteri iptal etmeye çalışır
Then   iptal reddedilir, sipariş APPROVED olarak kalır
```

**S7 – Teslimat (R4, K3)**
```
Given  kuryeye atanmış ve restoranda hazır (READY_FOR_PICKUP) bir sipariş
When   kurye teslim aldığını, ardından teslim ettiğini bildirir
Then   teslimat PICKED_UP → DELIVERED olur, ticket PICKED_UP olur
  And  kurye tekrar müsait hale gelir ve bekleyen teslimat varsa ona atanır
```

**S8 – Servis kesintisi (dayanıklılık)**
```
Given  Accounting servisi geçici olarak kapalı
When   müşteri sipariş verir
Then   sipariş APPROVAL_PENDING olarak kabul edilir, mesaj Kafka'da bekler
  And  servis geri geldiğinde saga kaldığı yerden tamamlanır
```

**S9 – Restoranın reddi (R5, Decline Order Saga)**
```
Given  AWAITING_ACCEPTANCE durumunda bir ticket
When   restoran siparişi bir nedenle reddeder
Then   ticket DECLINED olur
  And  ödeme yetkisi geri alınır, sipariş CANCELLED olur ve ret nedeni saklanır
  And  müşteri "Restoran reddetti" durumunu ve nedeni görür
```

**S10 – Kuryenin teslimatı bırakması (K4)**
```
Given  kuryeye atanmış, henüz teslim alınmamış bir teslimat
When   kurye teslimatı bırakır
Then   kurye molaya geçer, teslimat yeniden kurye bekler
  And  müsait başka bir kurye varsa teslimat hemen ona atanır
  And  müşteri yeniden "Kurye bekleniyor", ardından yeni kuryenin adını görür
```


## 5. İşlevsel olmayan gereksinimler

| Kategori | Gereksinim | Nasıl karşılanır |
|---|---|---|
| Ölçeklenebilirlik | Her servis bağımsız olarak çoğaltılabilmeli. | Durumsuz servisler, Kafka consumer group, Traefik yük dengeleme; `docker compose up --scale` ile gösterildi (outbox lideri, timeout bekçisi ve kurye ataması kopyalar arasında kilitle güvenli) |
| Dayanıklılık | Bir servisin çökmesi tüm sistemi durdurmamalı; mesaj kaybolmamalı. | Asenkron mesajlaşma, transactional outbox, Kafka kalıcılığı, geçici hatada süresiz retry + kalıcı hatada dead letter topic, saga zaman aşımı, gateway'de retry + health check + rate limit |
| Tutarlılık | Servisler arası işlemler sonunda tutarlı olmalı. | Saga + compensating transaction, semantic lock (`*_PENDING` durumları), idempotent consumer |
| Performans | Menü okumaları hızlı olmalı; sipariş sorguları servisler arası join gerektirmemeli. | Redis cache, CQRS okuma modeli (Order History) |
| Güvenlik | Yalnızca yetkili roller ilgili işlemleri yapabilmeli; hassas veri saklanmamalı. | JWT, gateway'de ForwardAuth, rol kontrolü, parola hash, kart numarasının yalnızca son 4 hanesi saklanır |
| Gözlemlenebilirlik | Bir siparişin tüm servislerdeki yolu izlenebilmeli. | Health check, JSON log + correlation id + trace id, OpenTelemetry + Jaeger (HTTP ve Kafka üzerinden tek trace), Prometheus + Grafana metrikleri |
| Bağımsız geliştirme/dağıtım | Servisler ayrı ayrı derlenip dağıtılabilmeli. | Servis başına container ve veritabanı, ortak chassis kütüphanesi |
| Test edilebilirlik | İş kuralları ve saga akışları otomatik test edilebilmeli. | Unit testler, uçtan uca saga testleri, CI |
