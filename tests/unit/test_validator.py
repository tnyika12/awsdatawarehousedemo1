from __future__ import annotations

import json

import pytest
from validator import ContractError, load_contract, validate_csv, validate_ndjson, validate_object

ORDERS_HEADER = (
    "order_id,customer_id,store_id,order_date,order_status,channel,currency,subtotal,"
    "tax_amount,shipping_amount,discount_amount,order_total,payment_method,updated_at\n"
)


def test_load_contract_returns_valid_schema():
    contract = load_contract("orders")
    assert contract["title"] == "Sales order header"
    assert "order_id" in contract["properties"]


def test_unknown_contract_raises():
    with pytest.raises(ContractError):
        load_contract("does_not_exist")


def test_valid_csv_passes_structural_validation():
    payload = (
        ORDERS_HEADER
        + "ORD-202612-000001,CUS-0000001,STR-001,2026-12-01,completed,web,USD,"
        "100.00,8.25,0.00,0.00,108.25,card,2026-12-01T10:00:00+00:00\n"
    ).encode()
    result = validate_csv(payload, load_contract("orders"))
    assert result.valid, result.errors
    assert result.record_count == 1


def test_missing_required_column_fails():
    payload = b"order_id,customer_id\nORD-202612-000001,CUS-0000001\n"
    result = validate_csv(payload, load_contract("orders"))
    assert not result.valid
    assert any("Missing required columns" in error for error in result.errors)


def test_type_mismatch_fails():
    payload = (
        ORDERS_HEADER
        + "ORD-202612-000001,CUS-0000001,STR-001,2026-12-01,completed,web,USD,"
        "not-a-number,8.25,0.00,0.00,108.25,card,2026-12-01T10:00:00+00:00\n"
    ).encode()
    result = validate_csv(payload, load_contract("orders"))
    assert not result.valid


def test_missing_values_are_left_for_quality_gate():
    payload = (
        ORDERS_HEADER
        + "ORD-202612-000001,,STR-001,2026-12-01,completed,web,USD,"
        "100.00,8.25,0.00,0.00,108.25,card,2026-12-01T10:00:00+00:00\n"
    ).encode()
    result = validate_csv(payload, load_contract("orders"))
    assert result.valid, result.errors


def test_ndjson_rejects_invalid_event():
    event = {
        "event_id": "EVT-00000000000000000001",
        "event_timestamp": "2026-12-01T10:00:00Z",
        "session_id": "SES-0000000000000001",
        "customer_id": "",
        "event_type": "page_view",
        "page_url": "/",
        "product_id": "",
        "device_type": "desktop",
        "referrer": "google",
        "user_agent": "pytest",
    }
    assert validate_ndjson(json.dumps(event).encode(), load_contract("web_events")).valid
    event["event_type"] = "teleport"
    assert not validate_ndjson(json.dumps(event).encode(), load_contract("web_events")).valid


def test_validate_object_routes_ndjson():
    event = {
        "event_id": "EVT-00000000000000000001",
        "event_timestamp": "2026-12-01T10:00:00Z",
        "session_id": "SES-0000000000000001",
        "customer_id": "",
        "event_type": "page_view",
        "page_url": "/",
        "product_id": "",
        "device_type": "desktop",
        "referrer": "google",
        "user_agent": "pytest",
    }
    assert validate_object(json.dumps(event).encode(), "web_events").valid
