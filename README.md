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
```

## Adresler

| Araç | Adres |
|---|---|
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

## Klasörler
- `services/` – mikroservisler
- `libs/` – ortak chassis kütüphanesi
- `frontend/` – React arayüz
- `infra/` – altyapı init script'leri
- `docs/` – analiz dokümanları
