# Food Delivery App – Mikroservis Paket Servis Sistemi

BLM5126 İleri Yazılım Mimarisi dönem projesi. Plan: [plan.md](plan.md) · Analiz: [docs/](docs/)

## Çalıştırma
Gereken: Docker + Docker Compose, `make`, `openssl`.

```bash
make up      # .env yoksa üretir, her şeyi ayağa kaldırır
make ps      # durum
make topics  # Kafka topic'leri
make down    # durdur
make clean   # verilerle birlikte sil
make rebuild-order-history  # sipariş geçmişini Kafka event'lerinden baştan kur (CQRS replay)
make seed    # demo verisi (aşağıdaki hesaplar); tekrar çalıştırılabilir
make dlq     # dead letter topic'teki mesajlar
make consumer-groups  # hangi kopya hangi partition'ı okuyor
```

**Arayüz:** http://localhost:8085 (aşağıdaki demo hesaplarından biriyle giriş yapın).

## Demo hesapları (`make seed`)
Tüm hesapların şifresi: `Demo1234!`

| Rol | E-posta | Not |
|---|---|---|
| Restoran | kebap@example.com | Davutpaşa Kebap Evi |
| Restoran | pide@example.com | Yıldız Pide Salonu (minimum sipariş 150 TL) |
| Restoran | evyemekleri@example.com | Boğaz Ev Yemekleri |
| Müşteri | ayse@example.com, mehmet@example.com | |
| Kurye | ali.kurye@example.com, zeynep.kurye@example.com | müsait |

Kart numarası `...0002` ile biterse ödeme reddedilir (compensation senaryosu).

## Adresler

| Araç | Adres |
|---|---|
| Arayüz (React) | http://localhost:8085 |
| API Gateway (Traefik) | http://localhost:8085/api/... |
| Traefik paneli | http://localhost:8095 |
| Kafka UI | http://localhost:8081 |
| Jaeger (dağıtık izleme) | http://localhost:16686 |
| Prometheus | http://localhost:9090 |
| Grafana (pano, giriş gerekmez) | http://localhost:3000 |
| PostgreSQL / MongoDB / Redis | localhost:15432 / 27017 / 6379 |

## Gözlemlenebilirlik
- **Bir siparişi izlemek:** Her API cevabında bir `X-Request-ID` header'ı döner. Önce bu id ile logda arayıp `trace_id`'yi bulun:

  ```bash
  docker compose logs order | grep <X-Request-ID>
  ```

  Sonra Jaeger'da `http://localhost:16686/trace/<trace_id>` adresini açın. Gateway, auth, saga'nın bütün adımları ve event'ler tek trace'te görünür. Ayrıca Jaeger'da servis olarak `traefik`, işlem olarak `POST` seçip arayabilirsiniz.
- **Metrikler:** Grafana ana sayfasındaki "Food Delivery – Servisler" panosu. Grafana admin şifresi `.env`'deki `GRAFANA_ADMIN_PASSWORD`.
- Ayrıntı: [docs/messaging.md §8](docs/messaging.md).

## Arayüz
Her rol giriş yapınca kendi ekranına gider; ekranlar 3 sn'de bir kendiliğinden yenilenir.

| Rol | Ekranlar |
|---|---|
| Müşteri | Restoranlar → menü → sepet → sipariş; Siparişlerim (durum, zaman çizelgesi, iptal) |
| Restoran | **Mutfak:** gelen siparişi hazır olma saatiyle kabul et → hazırlamaya başla → hazır; geçmiş. **Restoranım:** restoran yoksa oluştur, varsa menüyü düzenle |
| Kurye | Müsait ol / molaya çık; atanan teslimatı teslim al (restoran hazır deyince) → teslim et; geçmiş |

Üç rolü aynı anda denemek için üç ayrı tarayıcı penceresi (ya da gizli pencere) kullanın: ayse@example.com, kebap@example.com, zeynep.kurye@example.com. Teslimat, restoran siparişi kabul edince planlanır ve en uzun süredir boşta olan müsait kuryeye atanır.

Geliştirme (yığın `make up` ile çalışırken, API istekleri Vite proxy'siyle gateway'e gider):

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
npm test           # vitest
npm run lint       # biome
```

`make lint` / `make test` Python ile birlikte frontend'i de kontrol eder.

## Testler

```bash
make lint    # ruff + biome + tsc
make test    # unit/servis testleri: pytest (Python) + vitest (frontend)
make up      # e2e çalışan yığına karşı koşar
make e2e     # uçtan uca: API senaryoları (pytest, tests/e2e) + arayüz testi (Playwright, frontend/e2e)
```

E2E testleri her koşuda kendi kullanıcılarını ve restoranını oluşturur, tekrar tekrar çalıştırılabilir. Seed kuryeleri koşu boyunca molaya alınır, sonra geri açılır. Arayüz testi ilk kez çalışacaksa tarayıcı gerekir: `cd frontend && npx playwright install chromium`.

**CI:** `.github/workflows/ci.yml`. Her push'ta önce lint + unit testler, sonra temiz bir compose yığınında e2e koşar. Hata olursa servis logları ve Playwright raporu artifact olarak yüklenir.

## Ölçekleme
```bash
docker compose up -d --scale order=2 --scale kitchen=2 --wait
make consumer-groups   # partition'lar kopyalar arasında paylaşılır
```
Traefik panelinde (Services → order) iki server görünür. Prometheus her kopyayı ayrı hedef olarak kazır. Bir kopya durdurulursa (`docker stop fooddelivery-order-2`) gateway'in retry ve health check'i istekleri diğer kopyaya yönlendirir. Outbox yayını, saga zaman aşımı bekçisi ve kurye ataması kopyalar arasında kilitlerle korunur. Tek kopyaya dönmek için `--scale order=1 --scale kitchen=1` verin.

## Klasörler
- `services/` – mikroservisler
- `libs/` – ortak chassis kütüphanesi
- `frontend/` – React arayüz
- `infra/` – altyapı ayarları (Kafka topic'leri, DB init, Traefik middleware'leri, Prometheus, Grafana)
- `scripts/` – demo verisi (`seed.py`)
- `docs/` – analiz dokümanları
