"""CLI utility to inspect and replay Dead-Letter Queue (DLQ) records from GCS."""

from __future__ import annotations

import argparse
import json
import subprocess
from collections import Counter
from datetime import datetime, timezone
from typing import Any


def parse_dlq_lines(lines: list[str]) -> tuple[Counter[str], list[dict[str, Any]]]:
    """Parse JSONL DLQ records and summarize failure reasons."""
    reasons: Counter[str] = Counter()
    records: list[dict[str, Any]] = []

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
            reason = str(
                item.get("error")
                or item.get("reason")
                or item.get("error_message")
                or "unknown_error"
            )
            reasons[reason] += 1
            records.append(item)
        except json.JSONDecodeError:
            reasons["unparseable_dlq_json"] += 1

    return reasons, records


def extract_replay_payload(dlq_record: dict[str, Any]) -> str:
    """Extract the original raw payload from a DLQ envelope for replay."""
    payload = (
        dlq_record.get("raw_message")
        or dlq_record.get("raw_payload")
        or dlq_record.get("record")
        or dlq_record
    )
    if isinstance(payload, str):
        return payload
    return json.dumps(payload, separators=(",", ":"))


def list_dlq_objects(bucket: str, prefix: str = "") -> list[str]:
    """List GCS object URIs inside the DLQ bucket."""
    target = f"gs://{bucket}/{prefix.lstrip('/')}" if prefix else f"gs://{bucket}/"
    result = subprocess.run(
        ["gcloud", "storage", "ls", "-r", target],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return []
    return [
        line.strip()
        for line in result.stdout.splitlines()
        if line.strip().startswith("gs://") and not line.strip().endswith(":")
    ]


def read_gcs_object(uri: str) -> list[str]:
    """Stream lines from a GCS object URI."""
    result = subprocess.run(
        ["gcloud", "storage", "cat", uri],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.splitlines()


def cmd_inspect(project_id: str, stream: str) -> None:
    """Summarize DLQ failure counts and print sample rejected records."""
    bucket = f"{project_id}-dev-dlq"
    prefix = f"{stream}/" if stream != "all" else ""
    objects = list_dlq_objects(bucket, prefix)

    if not objects:
        print(f"No DLQ objects found under gs://{bucket}/{prefix}")
        return

    total_reasons: Counter[str] = Counter()
    samples: list[dict[str, Any]] = []

    for uri in objects:
        reasons, records = parse_dlq_lines(read_gcs_object(uri))
        total_reasons.update(reasons)
        if len(samples) < 3 and records:
            samples.extend(records[: 3 - len(samples)])

    print(f"Found {len(objects)} DLQ file(s) in gs://{bucket}/{prefix}")
    print("\nFailure Reason Breakdown:")
    for reason, count in total_reasons.most_common():
        print(f"  - {reason}: {count}")

    if samples:
        print("\nSample Rejected Records:")
        for sample in samples:
            print(f"  {json.dumps(sample)}")


def cmd_replay(project_id: str, stream: str, execute: bool) -> None:
    """Replay rejected records back to Pub/Sub (clickstream) or GCS Landing (orders)."""
    bucket = f"{project_id}-dev-dlq"
    objects = list_dlq_objects(bucket, f"{stream}/")

    if not objects:
        print(f"No DLQ objects found to replay under gs://{bucket}/{stream}/")
        return

    payloads: list[str] = []
    for uri in objects:
        _, records = parse_dlq_lines(read_gcs_object(uri))
        for rec in records:
            payloads.append(extract_replay_payload(rec))

    print(f"Prepared {len(payloads)} record(s) from {len(objects)} DLQ file(s) [{stream}].")

    if not execute:
        print("DRY RUN: Pass --execute to publish/upload replayed records.")
        for sample in payloads[:3]:
            print(f"  Sample payload: {sample}")
        return

    if stream == "clickstream":
        topic = "clickstream-events-dev"
        for payload in payloads:
            subprocess.run(
                [
                    "gcloud",
                    "pubsub",
                    "topics",
                    "publish",
                    topic,
                    f"--project={project_id}",
                    f"--message={payload}",
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        print(f"Published {len(payloads)} replayed message(s) to topic '{topic}'.")
    elif stream == "orders":
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dest_uri = f"gs://{project_id}-dev-landing/orders/replayed/orders_replay_{ts}.jsonl"
        body = "\n".join(payloads) + "\n"
        subprocess.run(
            ["gcloud", "storage", "cp", "-", dest_uri],
            input=body,
            text=True,
            check=True,
        )
        print(f"Uploaded {len(payloads)} replayed order(s) to '{dest_uri}'.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect and replay GCS DLQ records.")
    parser.add_argument("--project-id", required=True, help="GCP Project ID")
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect_p = subparsers.add_parser("inspect", help="Inspect DLQ records")
    inspect_p.add_argument(
        "--stream",
        choices=["all", "clickstream", "orders"],
        default="all",
        help="Target DLQ stream prefix",
    )

    replay_p = subparsers.add_parser("replay", help="Replay DLQ records")
    replay_p.add_argument(
        "--stream",
        choices=["clickstream", "orders"],
        required=True,
        help="Target stream to replay",
    )
    replay_p.add_argument(
        "--execute",
        action="store_true",
        help="Actually send records (defaults to dry-run)",
    )

    args = parser.parse_args()
    if args.command == "inspect":
        cmd_inspect(args.project_id, args.stream)
    elif args.command == "replay":
        cmd_replay(args.project_id, args.stream, args.execute)


if __name__ == "__main__":
    main()
