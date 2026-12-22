# Video senaryosu (en fazla 5 dakika)

Biçim: ekran kaydı ve canlı Türkçe anlatım. Önce diyagramlar üzerinden kısa bir mimari anlatımı, sonra sistemin canlı gösterimi.
Anlatım metni yaklaşık 430 kelimedir; okuması ~3:30 sürer, kalan süre ekrandaki beklemelere kalır.
Tablodaki süreler sahnenin bitmesi gereken zamandır.

## 1. Kayıttan önce hazırlık

1. Temiz veri için şu komutları sırayla çalıştır:
   - `make clean`: volume'ları siler, provalardan kalan siparişler gider.
   - `make up`
   - `make seed`
2. Zeynep'i müsait değil yap, böylece teslimatlar Ali'ye gider:
   - zeynep.kurye@example.com ile giriş yap.
   - Kurye ekranında "Molaya çık" düğmesine bas.
   - Çıkış yap.
3. Tarayıcıda üç pencere aç ve ekranı üçe böl. Pencerelerin hepsi http://localhost:8085 adresinde olsun:
   - Sol pencere, müşteri: ayse@example.com.
   - Orta pencere, restoran: kebap@example.com. Mutfak ekranı boş olmalı.
   - Sağ pencere, kurye: ali.kurye@example.com. Kurye müsait olmalı (düğmede "Molaya çık" yazar) ve atanmış teslimatı olmamalı.
   - Bütün şifreler `Demo1234!`.
4. Ayrı bir pencerede şu sekmeleri aç:
   - `docs/uml/png/component.png`
   - Traefik paneli: http://localhost:8095
   - Kafka UI: http://localhost:8081
   - Jaeger: http://localhost:16686
   - Grafana: http://localhost:3000. Açılacak pano "Food Delivery – Servisler", zaman aralığı "Last 15 minutes".
5. Bir terminal aç ve proje klasörüne geç. Şu iki komutu yazıp hazır beklet:
   - `docker compose stop accounting`
   - `docker compose up -d --no-deps accounting`
6. Kayıttan önce bir mutlu yol siparişini prova olarak baştan sona yürüt. Bu, Jaeger ve Grafana'yı da veriyle doldurur.
7. Ekranı 1920×1080 kaydet, tarayıcı yakınlaştırmasını %90 yap ve bildirimleri kapat.

> **Dikkat: accounting en fazla ~15 sn kapalı kalmalı.**
> - Saga adımının zaman aşımı 30 sn'dir. Accounting 30 sn'den uzun kapalı kalırsa sipariş "Reddedildi (SAGA_TIMEOUT)" olur. Bu da bir telafi gösterir, ama bu sahnede anlatılan bu değildir.
> - Servisi geri açmak için **`docker compose up -d --no-deps accounting`** kullan.
> - `docker compose start accounting` **kullanma**: bağımlılık olan `kafka-init`'i yeniden çalıştırır ve ~35 sn sürer (rapor.md, S49).

## 2. Sahneler

| # | Bitiş | Sahne | Ekranda |
|---|---|---|---|
| 1 | 0:15 | Giriş | Kapak ya da component diyagramı |
| 2 | 0:55 | Mimari | `component.png` |
| 3 | 1:10 | Çalışan sistem | Terminal `make ps`, Traefik paneli |
| 4 | 2:15 | Mutlu yol, üç rol | Üç pencere ve Kafka UI |
| 5 | 2:40 | Kart reddi | Müşteri penceresi |
| 6 | 3:10 | İptal ve restoranın reddi | Müşteri ve restoran pencereleri |
| 7 | 3:55 | Dayanıklılık | Terminal ve müşteri penceresi |
| 8 | 4:35 | İzleme | Jaeger ve Grafana |
| 9 | 4:55 | Kapanış | Component diyagramı |

### Sahne 1: Giriş (0:00–0:15)

**Anlatım:** "Merhaba. Bu videoda BLM5126 dersi için geliştirdiğim mikroservis tabanlı yemek siparişi sistemini anlatacağım. Önce mimariyi kısaca göstereceğim, sonra sistemi canlı çalıştıracağım."

### Sahne 2: Mimari (0:15–0:55)

**Ekranda:** `component.png`. Anlatırken fareyle ilgili kutuyu göster.

**Anlatım:** "Sistem sekiz FastAPI servisinden oluşuyor: kimlik doğrulama, müşteri, restoran, sipariş, mutfak, muhasebe, teslimat ve sipariş geçmişi. Her servisin kendi veritabanı var; bir servis başka bir servisin tablosuna erişmiyor. İstekler Traefik ağ geçidinden geçiyor; kimlik doğrulama burada, ForwardAuth ile yapılıyor. Servisler birbirleriyle Kafka üzerinden olaylarla konuşuyor. Mesajlar önce aynı veritabanı işleminde bir outbox tablosuna yazılıyor, sonra Kafka'ya yayınlanıyor. Böylece mesaj kaybolmuyor. Tüketiciler de aynı mesajı iki kez işlemiyor. Sipariş oluşturma, iptal ve restoranın reddi, sipariş servisindeki orkestrasyon sagalarıyla yönetiliyor. Sipariş geçmişi ise CQRS ile ayrı bir MongoDB görünümünde tutuluyor."

### Sahne 3: Çalışan sistem (0:55–1:10)

**Ekranda:** terminalde `make ps` ile her konteynerin durumunu göster, sonra Traefik panelinde HTTP router listesini aç.

**Anlatım:** "Bütün sistem Docker Compose ile tek komutla, make up ile ayağa kalkıyor. Traefik, servisleri etiketlerinden kendisi buluyor; burada her servisin bir yönlendirmesi görünüyor."

### Sahne 4: Mutlu yol, üç rol (1:10–2:15)

**Ekranda:**
1. Müşteri penceresinde "Davutpaşa Kebap Evi" restoranını aç ve ilk üründen iki tane ekle. "Sepete git"e bas.
2. Adres olarak "Yıldız Teknik Üniversitesi, Davutpaşa" yaz. Kart numarasını `4111 1111 1111 1111` gir. Siparişi ver.
3. Sipariş ekranında durum "Onay bekliyor"dan ~5 sn içinde "Restoranın onayı bekleniyor"a geçer.
4. Orta pencerede "Yeni sipariş" görünür; "Kabul et"e bas.
5. Sırayla "Hazırlamaya başla" ve "Hazır"a bas.
6. Sağ pencerede sırayla "Teslim aldım" ve "Teslim ettim"e bas.
7. Müşteri penceresinde durum "Teslim edildi" olur; zaman çizelgesini göster.
8. Kafka UI'da `order.events` konusunun (ve sagayı gösteren `order.saga-replies`) mesajlarını birkaç saniye göster.

**Anlatım:** "Ayşe olarak bir sipariş veriyorum. Sipariş servisi siparişi onay bekliyor durumunda kaydediyor ve Create Order sagasını başlatıyor. Saga sırayla müşteriyi doğruluyor, mutfakta bir bilet açıyor, kartı provizyonluyor ve bileti onaylıyor. Bunların hepsi Kafka mesajlarıyla oluyor. Birkaç saniye içinde sipariş onaylandı ve restoranın ekranına yeni sipariş düştü. Restoran kabul ediyor, hazırlıyor ve hazır diyor. Teslimat servisi müsait kuryeyi, yani Ali'yi atamıştı; Ali siparişi alıp teslim ediyor. Müşteri ekranı bu olayları sipariş geçmişi servisinden okuyor; durum ve zaman çizelgesi sayfa yenilenmeden ilerliyor. Kafka arayüzünde de bu siparişin olaylarını görebiliyoruz."

### Sahne 5: Kart reddi (2:15–2:40)

**Ekranda:** Aynı yolla yeni bir sipariş ver, ama kart numarası olarak `4000 0000 0000 0002` gir. ~5 sn sonra durum "Reddedildi" olur ve neden gösterilir.

**Anlatım:** "Şimdi reddedilen bir kartla sipariş veriyorum. Muhasebe servisi provizyonu reddediyor. Saga bu noktada telafi adımlarını geriye doğru çalıştırıyor: mutfaktaki bilet iptal ediliyor, sipariş de reddedildi durumuna geçiyor. Dağıtık bir işlem yok; tutarlılık telafi adımlarıyla sağlanıyor."

### Sahne 6: İptal ve restoranın reddi (2:40–3:10)

**Ekranda:**
1. Yeni bir sipariş ver. Onaylanınca "İptal et"e bas ve onay penceresini kabul et. Durum "İptal edildi" olur.
2. Bir sipariş daha ver. Orta pencerede "Reddet"e bas ve neden olarak "Restoran çok yoğun"u seç.
3. Müşteride "Restoran reddetti – Restoran çok yoğun" görünür.

**Anlatım:** "Müşteri, restoran kabul etmeden siparişi iptal edebiliyor. İptal sagası sürerken sipariş iptal bekliyor durumuna kilitleniyor. Bu bir semantik kilit; bu sırada siparişte başka bir değişiklik yapılamıyor. Restoran da siparişi bir neden seçerek reddedebiliyor. Bu durumda Decline Order sagası kartın provizyonunu geri alıyor ve müşteri nedeni görüyor."

### Sahne 7: Dayanıklılık (3:10–3:55)

**Ekranda:**
1. Terminalde `docker compose stop accounting` çalıştır.
2. Yeni bir sipariş ver. Durum "Onay bekliyor"da kalır.
3. ~10 sn bekle. **15 sn'yi geçme.**
4. `docker compose up -d --no-deps accounting` çalıştır.
5. ~5 sn içinde durum "Restoranın onayı bekleniyor" olur. Siparişten onaya kadar toplam ~20 sn geçer.

**Anlatım:** "Şimdi muhasebe servisini durduruyorum ve sipariş veriyorum. Sistem hata vermiyor; sipariş onay bekliyor. Kartı provizyonlama mesajı Kafka'da bekliyor, çünkü servisler birbirine senkron bağlı değil. Muhasebe servisini yeniden başlatıyorum. Servis bekleyen mesajı işliyor ve saga kaldığı yerden devam ediyor. Sipariş onaylandı. Servis otuz saniyeden uzun kapalı kalsaydı saga zaman aşımına uğrar ve siparişi güvenli şekilde reddederdi."

### Sahne 8: İzleme (3:55–4:35)

**Ekranda:**
1. Jaeger'da Service olarak `order` seç ve "Find Traces"e bas. Sipariş oluşturma isteğinin izini aç; servislere dağılan span'leri göster.
2. Grafana'da "Food Delivery – Servisler" panosunu aç. İstek/sn, p95 gecikme ve "Kafka mesajları" grafiklerini göster.

**Anlatım:** "Her servis OpenTelemetry ile iz gönderiyor. Jaeger'da tek bir siparişin izi ağ geçidinden başlayıp Kafka mesajları üzerinden bütün servislere uzanıyor. Grafana panosunda Prometheus metrikleri var: servis başına istek sayısı, p95 gecikme, hata oranı ve işlenen Kafka mesajları. Az önceki siparişler grafiklerde görülüyor."

### Sahne 9: Kapanış (4:35–4:55)

**Ekranda:** component diyagramı.

**Anlatım:** "Sistem birim, entegrasyon ve uçtan uca testlerle doğrulandı. İyileştirme olarak Kubernetes'e geçiş, Kafka ve veritabanlarının çoğaltılması ve sipariş değiştirme sagası düşünülebilir. Ayrıntılar raporda. Dinlediğiniz için teşekkürler."

## 3. Notlar

- Aksiyonların tamamı kesintisiz yapılırsa yaklaşık 70 sn sürer (prova: 66 sn). Kalan süre anlatıma ve bekleme anlarına ayrılmıştır.
- Bir sahne aksarsa kaydı durdurmadan sonraki sahneye geç; montajda kesilebilir.
- Süre aşılırsa önce Sahne 3'ü, sonra Sahne 6'nın iptal kısmını kısalt.
- Kurye bırakma akışı (`seq-courier-release`) süre nedeniyle videoya girmedi. Raporda ve diyagramda anlatılıyor.
