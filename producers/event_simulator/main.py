import csv
import io
import json
import logging
import os
import random
import sys
import uuid
from datetime import UTC, datetime

from faker import Faker
from google.cloud import pubsub_v1, storage

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)
fake = Faker()


def generate_correlated_traffic(num_sessions: int = 200) -> tuple[list[dict], list[dict]]:
    """Generates clickstream events and correlated order records with ~2% injected anomalies."""
    clickstream_events: list[dict] = []
    orders: list[dict] = []
    now = datetime.now(UTC)

    for _ in range(num_sessions):
        session_id = f"sess_{uuid.uuid4().hex[:12]}"
        user_id = f"usr_{random.randint(1000, 9999)}"
        product_id = f"prod_{random.randint(100, 250)}"

        # Funnel progression probabilities
        funnel = ["page_view"]
        if random.random() < 0.45:
            funnel.append("add_to_cart")
        if "add_to_cart" in funnel and random.random() < 0.50:
            funnel.append("checkout_start")
        if "checkout_start" in funnel and random.random() < 0.70:
            funnel.append("checkout_complete")

        for step in funnel:
            event = {
                "event_id": str(uuid.uuid4()),
                "session_id": session_id,
                "user_id": user_id,
                "event_type": step,
                "product_id": product_id,
                "page_url": f"https://shop.example.com/p/{product_id}",
                "event_timestamp": now.isoformat(),
            }
            # Inject ~2% malformed clickstream events
            if random.random() < 0.02:
                event["event_timestamp"] = "INVALID_TIMESTAMP"
            clickstream_events.append(event)

        # Create corresponding order record for completed checkouts (or tracking-gap orders)
        if "checkout_complete" in funnel or random.random() < 0.03:
            order = {
                "order_id": f"ord_{uuid.uuid4().hex[:10]}",
                "session_id": session_id,
                "user_id": user_id,
                "order_status": random.choices(
                    ["PAID", "REFUNDED", "CANCELLED"], [0.9, 0.06, 0.04]
                )[0],
                "total_amount": round(random.uniform(15.0, 450.0), 2),
                "currency": "INR",
                "order_timestamp": now.isoformat(),
            }
            # Inject ~2% malformed order records (negative amount)
            if random.random() < 0.02:
                order["total_amount"] = -99.99
            orders.append(order)

    return clickstream_events, orders


def publish_clickstream(project_id: str, topic_name: str, events: list[dict]) -> None:
    publisher = pubsub_v1.PublisherClient()
    topic_path = publisher.topic_path(project_id, topic_name)
    futures = []

    for event in events:
        payload = json.dumps(event).encode("utf-8")
        # Attach event_id attribute for Dataflow Pub/Sub deduplication
        future = publisher.publish(topic_path, data=payload, event_id=event["event_id"])
        futures.append(future)

    for future in futures:
        future.result()
    logger.info("Published %d clickstream events to %s", len(events), topic_path)


def upload_orders_batch(bucket_name: str, run_date: str, orders: list[dict]) -> None:
    if not orders:
        logger.warning("No orders generated for %s", run_date)
        return

    client = storage.Client()
    bucket = client.bucket(bucket_name)
    blob_path = f"orders/{run_date}/orders_{uuid.uuid4().hex[:6]}.csv"
    blob = bucket.blob(blob_path)

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(orders[0].keys()))
    writer.writeheader()
    writer.writerows(orders)

    blob.upload_from_string(output.getvalue(), content_type="text/csv")
    logger.info("Uploaded %d orders to gs://%s/%s", len(orders), bucket_name, blob_path)


def main() -> None:
    project_id = os.environ["GCP_PROJECT"]
    topic_name = os.environ["PUBSUB_TOPIC"]
    landing_bucket = os.environ["LANDING_BUCKET"]
    mode = os.getenv("PRODUCER_MODE", "both")  # 'clickstream', 'orders', or 'both'
    num_sessions = int(os.getenv("NUM_SESSIONS", "250"))
    run_date = os.getenv("RUN_DATE", datetime.now(UTC).strftime("%Y-%m-%d"))

    events, orders = generate_correlated_traffic(num_sessions=num_sessions)

    if mode in ("clickstream", "both"):
        publish_clickstream(project_id, topic_name, events)
    if mode in ("orders", "both"):
        upload_orders_batch(landing_bucket, run_date, orders)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        logger.exception("Producer execution failed: %s", exc)
        sys.exit(1)
