import csv
import io
import json
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

import apache_beam as beam
from apache_beam import pvalue

VALID_ORDER_STATUSES = {"PAID", "REFUNDED", "CANCELLED"}
EXPECTED_COLUMNS = [
    "order_id",
    "session_id",
    "user_id",
    "order_status",
    "total_amount",
    "currency",
    "order_timestamp",
]


class ParseAndValidateOrderCsvFn(beam.DoFn):
    """Parses raw CSV lines (skipping header) and validates order business rules."""

    DLQ_TAG = "dead_letter"

    def process(self, line: str):
        stripped = line.strip()
        if not stripped or stripped.startswith("order_id,"):
            return

        try:
            row_values = next(csv.reader(io.StringIO(stripped)))
            if len(row_values) != len(EXPECTED_COLUMNS):
                raise ValueError(
                    f"Expected {len(EXPECTED_COLUMNS)} columns, got {len(row_values)}"
                )

            record = dict(zip(EXPECTED_COLUMNS, row_values))

            if not record["order_id"] or not record["session_id"] or not record["user_id"]:
                raise ValueError("Missing required identifier (order_id, session_id, or user_id)")

            status = record["order_status"].strip().upper()
            if status not in VALID_ORDER_STATUSES:
                raise ValueError(f"Invalid order_status: {status}")

            try:
                amount = Decimal(record["total_amount"])
            except InvalidOperation as exc:
                raise ValueError(f"Invalid numeric total_amount: {record['total_amount']}") from exc

            if amount <= Decimal("0"):
                raise ValueError(f"Non-positive total_amount rejected: {amount}")

            parsed_ts = datetime.fromisoformat(record["order_timestamp"].replace("Z", "+00:00"))
            normalized_ts = parsed_ts.astimezone(UTC).isoformat()

            clean_row = {
                "order_id": record["order_id"].strip(),
                "session_id": record["session_id"].strip(),
                "user_id": record["user_id"].strip(),
                "order_status": status,
                "total_amount": str(amount.quantize(Decimal("0.01"))),
                "currency": record["currency"].strip().upper() or "INR",
                "order_timestamp": normalized_ts,
                "loaded_at": datetime.now(UTC).isoformat(),
            }
            yield clean_row

        except Exception as exc:
            dlq_payload = json.dumps(
                {
                    "error_reason": str(exc),
                    "failed_at": datetime.now(UTC).isoformat(),
                    "raw_line": stripped,
                }
            )
            yield pvalue.TaggedOutput(self.DLQ_TAG, dlq_payload)
