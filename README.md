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
| Jaeger | http://localhost:16686 |
| PostgreSQL / MongoDB / Redis | localhost:15432 / 27017 / 6379 |

## Klasörler
- `services/` – mikroservisler
- `libs/` – ortak chassis kütüphanesi
- `frontend/` – React arayüz
- `infra/` – altyapı init script'leri
- `docs/` – analiz dokümanları
