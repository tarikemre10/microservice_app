#!/bin/bash
# docs/messaging.md'deki topic'leri oluşturur. Tekrar çalıştırılması güvenlidir.
set -euo pipefail

# Domain event'leri: süresiz saklanır (retention.ms=-1). Order History okuma modeli bu
# topic'lerden baştan kurulabilir (make rebuild-order-history); varsayılan 7 günlük saklama
# süresiyle daha eski siparişlerin geçmişi replay'de kaybolurdu. Kafka burada basit bir
# event log'u görevi görür (ayrı bir event store yok).
EVENT_TOPICS=(
  auth.events
  restaurant.events
  order.events
  kitchen.events
  delivery.events
)

# Komut, cevap ve dead letter topic'leri: geçici mesajlar, varsayılan saklama süresi yeterli.
OTHER_TOPICS=(
  consumer.commands
  kitchen.commands
  accounting.commands
  order.saga-replies
  dead-letters
)

kafka() { "/opt/kafka/bin/$1" --bootstrap-server "$BOOTSTRAP_SERVER" "${@:2}"; }

for topic in "${EVENT_TOPICS[@]}" "${OTHER_TOPICS[@]}"; do
  kafka kafka-topics.sh --create --if-not-exists --topic "$topic" \
    --partitions "$TOPIC_PARTITIONS" --replication-factor 1
done

# Ayrı adım: topic önceden (eski ayarla) oluşturulmuşsa da süresiz saklamaya geçer.
for topic in "${EVENT_TOPICS[@]}"; do
  kafka kafka-configs.sh --alter --entity-type topics --entity-name "$topic" \
    --add-config retention.ms=-1
done

echo "Topics:"
kafka kafka-topics.sh --list
