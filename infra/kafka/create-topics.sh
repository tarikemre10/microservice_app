#!/bin/bash
# docs/messaging.md'deki topic'leri oluşturur. Tekrar çalıştırılması güvenlidir.
set -euo pipefail

TOPICS=(
  auth.events
  restaurant.events
  order.events
  kitchen.events
  delivery.events
  consumer.commands
  kitchen.commands
  accounting.commands
  order.saga-replies
  dead-letters
)

for topic in "${TOPICS[@]}"; do
  /opt/kafka/bin/kafka-topics.sh --bootstrap-server "$BOOTSTRAP_SERVER" \
    --create --if-not-exists --topic "$topic" \
    --partitions "$TOPIC_PARTITIONS" --replication-factor 1
done

echo "Topics:"
/opt/kafka/bin/kafka-topics.sh --bootstrap-server "$BOOTSTRAP_SERVER" --list
