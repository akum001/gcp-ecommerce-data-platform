"""Unit tests for scripts/dlq_manager.py."""

from scripts.dlq_manager import extract_replay_payload, parse_dlq_lines


def test_parse_dlq_lines_summarizes_reasons() -> None:
    lines = [
        '{"error": "missing_event_id", "raw_message": "{\\"user_id\\": \\"u1\\"}"}',
        '{"error": "missing_event_id", "raw_message": "{\\"user_id\\": \\"u2\\"}"}',
        '{"reason": "invalid_amount", "record": {"order_id": "o1", "total_amount": -5}}',
        "not-even-json",
    ]
    reasons, records = parse_dlq_lines(lines)

    assert reasons["missing_event_id"] == 2
    assert reasons["invalid_amount"] == 1
    assert reasons["unparseable_dlq_json"] == 1
    assert len(records) == 3


def test_extract_replay_payload_handles_string_and_dict() -> None:
    str_record = {"error": "bad_ts", "raw_message": '{"event_id":"e1"}'}
    dict_record = {"reason": "bad_status", "record": {"order_id": "o9", "status": "PAID"}}

    assert extract_replay_payload(str_record) == '{"event_id":"e1"}'
    assert extract_replay_payload(dict_record) == '{"order_id":"o9","status":"PAID"}'
