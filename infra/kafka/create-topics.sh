#!/bin/bash
# Creates the topics listed in docs/messaging.md. Safe to rerun.
set -euo pipefail

# Domain events are kept forever (retention.ms=-1) so the Order History read model can be rebuilt
# from them (make rebuild-order-history). With the default 7-day retention older orders would be
# lost on replay. Kafka acts as a simple event log here (no separate event store).
EVENT_TOPICS=(
  auth.events
  restaurant.events
  order.events
  kitchen.events
  delivery.events
)

# Command, reply and dead letter topics: transient messages, default retention is enough.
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

# Separate step so topics created earlier with the old setting also switch to infinite retention.
for topic in "${EVENT_TOPICS[@]}"; do
  kafka kafka-configs.sh --alter --entity-type topics --entity-name "$topic" \
    --add-config retention.ms=-1
done

echo "Topics:"
kafka kafka-topics.sh --list
