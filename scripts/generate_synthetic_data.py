#!/usr/bin/env python3
"""Generate a reproducible, realistic retail dataset for the Nexus data platform.

The generator writes Bronze-style objects under::

    <output>/bronze/<source>/<entity>/ingest_date=YYYY-MM-DD/<file>

Each object has a sidecar ``_manifest.json`` containing its checksum, record
count, schema version, and idempotency key. The data is entirely fictitious.

Examples
--------
Generate two years of data for local development::

    python scripts/generate_synthetic_data.py --output data/generated

Generate a small dataset for unit tests::

    python scripts/generate_synthetic_data.py --output /tmp/nexus \
        --customers 200 --orders 2000 --days 90 --events-per-order 2
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

try:
    from faker import Faker
except ImportError:  # pragma: no cover - exercised only when dependency is absent
    Faker = None  # type: ignore[assignment,misc]

SCHEMA_VERSION = "1.0.0"
MANIFEST_VERSION = "1.0"

REGIONS = {
    "Northeast": ["NY", "NJ", "MA", "PA", "CT"],
    "Southeast": ["FL", "GA", "NC", "TN", "VA"],
    "Midwest": ["IL", "OH", "MI", "MN", "MO"],
    "Southwest": ["TX", "AZ", "NM", "OK", "NV"],
    "West": ["CA", "WA", "OR", "CO", "UT"],
}

CATEGORIES = {
    "Apparel": ["Outerwear", "Tops", "Bottoms", "Footwear", "Accessories"],
    "Home": ["Kitchen", "Bedding", "Decor", "Furniture", "Lighting"],
    "Electronics": ["Audio", "Wearables", "Smart Home", "Computing", "Accessories"],
    "Beauty": ["Skincare", "Haircare", "Fragrance", "Cosmetics", "Bath"],
    "Outdoor": ["Camping", "Fitness", "Cycling", "Water Sports", "Travel"],
}

BRANDS = [
    "Aster & Co", "Bluepine", "Cedarworks", "Driftline", "Ember Goods",
    "Fieldnote", "Granite Row", "Harbor Lane", "Ironleaf", "Juniper House",
    "Kestrel", "Lumen Studio", "Meadowform", "Northbeam", "Oak & Oar",
    "Pinecrest", "Quarry", "Redwood Supply", "Saltwater", "Terrain Lab",
]

LOYALTY_TIERS = ["Bronze", "Silver", "Gold", "Platinum"]
LOYALTY_WEIGHTS = [0.55, 0.27, 0.13, 0.05]
ORDER_STATUSES = ["completed", "shipped", "processing", "cancelled", "returned"]
ORDER_STATUS_WEIGHTS = [0.84, 0.08, 0.04, 0.02, 0.02]
CHANNELS = ["web", "store", "marketplace"]
CHANNEL_WEIGHTS = [0.52, 0.33, 0.15]
PAYMENT_METHODS = ["card", "paypal", "apple_pay", "gift_card", "bank_transfer"]
DEVICE_TYPES = ["desktop", "mobile", "tablet"]
EVENT_TYPES = ["page_view", "product_view", "add_to_cart", "checkout_start", "purchase"]
EVENT_WEIGHTS = [0.55, 0.25, 0.10, 0.06, 0.04]
RETURN_REASONS = ["size", "damaged", "not_as_described", "changed_mind", "late_delivery"]

CUSTOMER_FIELDS = [
    "customer_id", "first_name", "last_name", "email", "phone", "address_line1", "city",
    "state", "postal_code", "country", "loyalty_tier", "signup_date", "birth_date",
    "marketing_opt_in", "snapshot_date",
]
PRODUCT_FIELDS = [
    "product_id", "sku", "product_name", "category", "subcategory", "brand", "unit_cost",
    "list_price", "launch_date", "is_active", "snapshot_date",
]
STORE_FIELDS = [
    "store_id", "store_name", "region", "city", "state", "country", "store_type",
    "square_feet", "opened_date",
]
ORDER_FIELDS = [
    "order_id", "customer_id", "store_id", "order_date", "order_status", "channel",
    "currency", "subtotal", "tax_amount", "shipping_amount", "discount_amount",
    "order_total", "payment_method", "updated_at",
]
ORDER_ITEM_FIELDS = [
    "order_item_id", "order_id", "product_id", "quantity", "unit_price",
    "discount_amount", "line_total",
]
PAYMENT_FIELDS = [
    "payment_id", "order_id", "payment_date", "payment_method", "amount",
    "payment_status", "transaction_ref",
]
RETURN_FIELDS = [
    "return_id", "order_id", "order_item_id", "return_date", "reason_code",
    "quantity_returned", "refund_amount", "status",
]


@dataclass(frozen=True)
class GeneratedFile:
    """A single generated object and its manifest."""

    path: Path
    source: str
    entity: str
    record_count: int
    checksum: str


def month_starts(start: date, end: date) -> list[date]:
    """Return the first day of every month intersecting the date range."""
    months: list[date] = []
    cursor = date(start.year, start.month, 1)
    while cursor <= end:
        months.append(cursor)
        cursor = date(cursor.year + (cursor.month == 12), (cursor.month % 12) + 1, 1)
    return months


def month_end(month_start: date) -> date:
    next_month = date(month_start.year + (month_start.month == 12), (month_start.month % 12) + 1, 1)
    return next_month - timedelta(days=1)


def weighted_choice(rng: random.Random, values: Sequence[str], weights: Sequence[float]) -> str:
    return rng.choices(values, weights=weights, k=1)[0]


class RetailGenerator:
    """Deterministic retail data generator."""

    def __init__(self, seed: int, customers: int, orders: int, days: int, events_per_order: int) -> None:
        if Faker is None:
            raise RuntimeError("Faker is required: pip install faker")
        self.rng = random.Random(seed)  # nosec B311
        self.fake = Faker("en_US")
        self.fake.seed_instance(seed)
        self.customer_count = customers
        self.order_count = orders
        self.days = days
        self.events_per_order = events_per_order
        self.today = date.today()
        self.start_date = self.today - timedelta(days=days)
        self.stores = self._build_stores()
        self.products = self._build_products()

    # ------------------------------------------------------------------
    # Reference data
    # ------------------------------------------------------------------
    def _build_stores(self) -> list[dict[str, Any]]:
        stores: list[dict[str, Any]] = []
        region_names = list(REGIONS)
        for index in range(24):
            region = region_names[index % len(region_names)]
            state = self.rng.choice(REGIONS[region])
            city = self.fake.city()
            stores.append(
                {
                    "store_id": f"STR-{index + 1:03d}",
                    "store_name": f"{city} {self.rng.choice(['Flagship', 'Market', 'Outpost', 'Collective'])}",
                    "region": region,
                    "city": city,
                    "state": state,
                    "country": "US",
                    "store_type": self.rng.choice(["flagship", "standard", "outlet"]),
                    "square_feet": self.rng.randint(2_500, 24_000),
                    "opened_date": self.fake.date_between(start_date="-15y", end_date="-1y").isoformat(),
                }
            )
        return stores

    def _build_products(self) -> list[dict[str, Any]]:
        products: list[dict[str, Any]] = []
        category_names = list(CATEGORIES)
        for index in range(480):
            category = category_names[index % len(category_names)]
            subcategory = self.rng.choice(CATEGORIES[category])
            cost = round(self.rng.uniform(4, 220), 2)
            markup = self.rng.uniform(1.6, 3.1)
            products.append(
                {
                    "product_id": f"PRD-{index + 1:05d}",
                    "sku": f"{category[:3].upper()}-{subcategory[:3].upper()}-{index + 1:05d}",
                    "product_name": f"{self.rng.choice(BRANDS)} {self.fake.word().title()} {subcategory[:-1] if subcategory.endswith('s') else subcategory}",
                    "category": category,
                    "subcategory": subcategory,
                    "brand": self.rng.choice(BRANDS),
                    "unit_cost": cost,
                    "list_price": round(cost * markup, 2),
                    "launch_date": self.fake.date_between(start_date="-6y", end_date="-30d").isoformat(),
                    "is_active": self.rng.random() > 0.04,
                }
            )
        return products

    # ------------------------------------------------------------------
    # Snapshots and transactions
    # ------------------------------------------------------------------
    def _customer_snapshot(self, snapshot_date: date, previous: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
        if previous is None:
            customers: list[dict[str, Any]] = []
            for index in range(self.customer_count):
                customers.append(self._new_customer(index))
        else:
            customers = [dict(row) for row in previous]
            for row in customers:
                if self.rng.random() < 0.015:
                    row["loyalty_tier"] = weighted_choice(self.rng, LOYALTY_TIERS, LOYALTY_WEIGHTS)
                if self.rng.random() < 0.008:
                    row["address_line1"] = self.fake.street_address()
                    row["city"] = self.fake.city()
                    row["state"] = self.fake.state_abbr()
                    row["postal_code"] = self.fake.postcode()
                if self.rng.random() < 0.005:
                    row["marketing_opt_in"] = not row["marketing_opt_in"]
        for row in customers:
            row["snapshot_date"] = snapshot_date.isoformat()
        return customers

    def _new_customer(self, index: int) -> dict[str, Any]:
        first = self.fake.first_name()
        last = self.fake.last_name()
        signup = self.fake.date_between(start_date="-6y", end_date="-1d")
        return {
            "customer_id": f"CUS-{index + 1:07d}",
            "first_name": first,
            "last_name": last,
            "email": f"{first.lower()}.{last.lower()}.{index + 1}@example.com",
            "phone": self.fake.numerify("###-###-####"),
            "address_line1": self.fake.street_address(),
            "city": self.fake.city(),
            "state": self.fake.state_abbr(),
            "postal_code": self.fake.postcode(),
            "country": "US",
            "loyalty_tier": weighted_choice(self.rng, LOYALTY_TIERS, LOYALTY_WEIGHTS),
            "signup_date": signup.isoformat(),
            "birth_date": self.fake.date_of_birth(minimum_age=18, maximum_age=80).isoformat(),
            "marketing_opt_in": self.rng.random() < 0.62,
        }

    def _product_snapshot(self, snapshot_date: date, previous: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
        products = [dict(row) for row in (previous or self.products)]
        for row in products:
            if self.rng.random() < 0.02:
                drift = self.rng.uniform(0.93, 1.08)
                row["list_price"] = round(float(row["list_price"]) * drift, 2)
                row["unit_cost"] = round(float(row["unit_cost"]) * self.rng.uniform(0.97, 1.04), 2)
            if self.rng.random() < 0.003:
                row["is_active"] = not row["is_active"]
        for row in products:
            row["snapshot_date"] = snapshot_date.isoformat()
        return products

    def _orders_for_month(
        self,
        month_start: date,
        customers: list[dict[str, Any]],
        products: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        orders: list[dict[str, Any]] = []
        items: list[dict[str, Any]] = []
        payments: list[dict[str, Any]] = []
        returns: list[dict[str, Any]] = []

        months = max(1, len(month_starts(self.start_date, self.today)))
        per_month = max(1, self.order_count // months)
        end_of_month = min(month_end(month_start), self.today)
        active_products = [product for product in products if product["is_active"]] or products
        item_counter = 0

        for _ in range(per_month):
            order_date = self.fake.date_between_dates(date_start=month_start, date_end=end_of_month)
            customer = self.rng.choice(customers)
            channel = weighted_choice(self.rng, CHANNELS, CHANNEL_WEIGHTS)
            store = self.rng.choice(self.stores)
            order_id = f"ORD-{order_date.strftime('%Y%m')}-{self.rng.randint(100000, 999999)}"
            line_count = self.rng.choices([1, 2, 3, 4, 5], weights=[0.35, 0.30, 0.20, 0.10, 0.05], k=1)[0]
            subtotal = 0.0
            for _line in range(line_count):
                product = self.rng.choice(active_products)
                quantity = self.rng.choices([1, 2, 3], weights=[0.78, 0.17, 0.05], k=1)[0]
                unit_price = round(float(product["list_price"]) * self.rng.uniform(0.85, 1.0), 2)
                discount = round(unit_price * quantity * self.rng.choice([0, 0, 0, 0.05, 0.10]), 2)
                line_total = round(unit_price * quantity - discount, 2)
                subtotal += line_total
                item_counter += 1
                items.append(
                    {
                        "order_item_id": f"OIT-{item_counter:09d}",
                        "order_id": order_id,
                        "product_id": product["product_id"],
                        "quantity": quantity,
                        "unit_price": unit_price,
                        "discount_amount": discount,
                        "line_total": line_total,
                    }
                )

            subtotal = round(subtotal, 2)
            tax_amount = round(subtotal * 0.0825, 2)
            shipping_amount = 0.0 if subtotal >= 75 else 5.99
            discount_amount = round(subtotal * self.rng.choice([0, 0, 0, 0.05]), 2)
            order_total = round(subtotal + tax_amount + shipping_amount - discount_amount, 2)
            status = weighted_choice(self.rng, ORDER_STATUSES, ORDER_STATUS_WEIGHTS)
            orders.append(
                {
                    "order_id": order_id,
                    "customer_id": customer["customer_id"],
                    "store_id": store["store_id"],
                    "order_date": order_date.isoformat(),
                    "order_status": status,
                    "channel": channel,
                    "currency": "USD",
                    "subtotal": subtotal,
                    "tax_amount": tax_amount,
                    "shipping_amount": shipping_amount,
                    "discount_amount": discount_amount,
                    "order_total": order_total,
                    "payment_method": weighted_choice(self.rng, PAYMENT_METHODS, [0.62, 0.14, 0.12, 0.08, 0.04]),
                    "updated_at": datetime.combine(order_date, datetime.min.time(), tzinfo=UTC).isoformat(),
                }
            )

            if status in {"completed", "shipped", "returned"}:
                payments.append(
                    {
                        "payment_id": f"PAY-{self.rng.randint(10**11, 10**12 - 1)}",
                        "order_id": order_id,
                        "payment_date": order_date.isoformat(),
                        "payment_method": orders[-1]["payment_method"],
                        "amount": order_total,
                        "payment_status": "captured" if status != "returned" else "refunded",
                        "transaction_ref": f"TXN-{self.rng.getrandbits(48):012X}",
                    }
                )

            if status == "returned" and items:
                return_item = self.rng.choice([item for item in items if item["order_id"] == order_id])
                returns.append(
                    {
                        "return_id": f"RET-{self.rng.randint(100000, 999999)}",
                        "order_id": order_id,
                        "order_item_id": return_item["order_item_id"],
                        "return_date": (order_date + timedelta(days=self.rng.randint(2, 21))).isoformat(),
                        "reason_code": self.rng.choice(RETURN_REASONS),
                        "quantity_returned": 1,
                        "refund_amount": round(float(return_item["line_total"]), 2),
                        "status": self.rng.choice(["approved", "refunded", "pending"]),
                    }
                )

        return orders, items, payments, returns

    def _web_events_for_month(self, month_start: date, customers: list[dict[str, Any]], products: list[dict[str, Any]]) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        end_of_month = min(month_end(month_start), self.today)
        per_month = max(1, self.order_count // max(1, len(month_starts(self.start_date, self.today))))
        sessions = max(1, int(per_month * self.events_per_order / 3.5))
        for _ in range(sessions):
            session_id = f"SES-{self.rng.getrandbits(64):016X}"
            known_customer = self.rng.random() < 0.58
            customer_id = self.rng.choice(customers)["customer_id"] if known_customer else ""
            event_count = self.rng.randint(1, 6)
            timestamp = datetime.combine(
                self.fake.date_between_dates(date_start=month_start, date_end=end_of_month),
                datetime.min.time(),
                tzinfo=UTC,
            ) + timedelta(seconds=self.rng.randint(0, 86399))
            for _ in range(event_count):
                event_type = weighted_choice(self.rng, EVENT_TYPES, EVENT_WEIGHTS)
                product = self.rng.choice(products) if event_type in {"product_view", "add_to_cart"} else None
                timestamp += timedelta(seconds=self.rng.randint(5, 420))
                events.append(
                    {
                        "event_id": f"EVT-{self.rng.getrandbits(80):020X}",
                        "event_timestamp": timestamp.isoformat().replace("+00:00", "Z"),
                        "session_id": session_id,
                        "customer_id": customer_id,
                        "event_type": event_type,
                        "page_url": f"/{event_type.replace('_', '-')}/{product['product_id'] if product else ''}",
                        "product_id": product["product_id"] if product else "",
                        "device_type": weighted_choice(self.rng, DEVICE_TYPES, [0.48, 0.44, 0.08]),
                        "referrer": self.rng.choice(["google", "direct", "email", "social", "affiliate"]),
                        "user_agent": self.rng.choice(
                            [
                                "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                                "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5)",
                                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X)",
                                "Mozilla/5.0 (Linux; Android 14; Pixel 8)",
                            ]
                        ),
                    }
                )
        return events


def inject_dirty_rows(
    rows: list[dict[str, Any]], rate: float, rng: random.Random, entity: str
) -> tuple[list[dict[str, Any]], int]:
    """Inject realistic defects for the quality/quarantine demonstration."""
    if rate <= 0 or not rows:
        return rows, 0
    dirty_count = max(1, int(len(rows) * rate))
    indices = rng.sample(range(len(rows)), k=min(dirty_count, len(rows)))
    for index in indices:
        row = dict(rows[index])
        defect = rng.choice(["missing_key", "negative_amount", "invalid_status", "bad_date", "duplicate"])
        if defect == "missing_key" and entity == "orders":
            row["customer_id"] = ""
        elif defect == "negative_amount" and entity == "order_items":
            row["quantity"] = -abs(int(row["quantity"]))
            row["line_total"] = -abs(float(row["line_total"]))
        elif defect == "invalid_status" and entity == "orders":
            row["order_status"] = "unknown_status"
        elif defect == "bad_date" and entity == "orders":
            row["order_date"] = "2026-13-45"
        elif defect == "duplicate" and entity == "orders":
            row = dict(rows[indices[0]])
        rows[index] = row
    return rows, dirty_count


def write_csv(path: Path, rows: Iterable[dict[str, Any]], fieldnames: Sequence[str]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
            count += 1
    return count


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, separators=(",", ":"), default=str) + "\n")
            count += 1
    return count


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_manifest(
    path: Path,
    *,
    source: str,
    entity: str,
    record_count: int,
    schema_version: str = SCHEMA_VERSION,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    generated_at = generated_at or datetime.now(UTC)
    checksum = sha256_file(path)
    manifest = {
        "manifest_version": MANIFEST_VERSION,
        "source": source,
        "entity": entity,
        "object_key": path.as_posix(),
        "checksum_sha256": checksum,
        "size_bytes": path.stat().st_size,
        "record_count": record_count,
        "schema_version": schema_version,
        "idempotency_key": f"{source}:{entity}:{path.stem}:{checksum[:12]}",
        "ingested_at": generated_at.isoformat(),
        "generated_by": "scripts/generate_synthetic_data.py",
    }
    manifest_path = path.with_name("_manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def emit(
    output: Path,
    *,
    source: str,
    entity: str,
    logical_date: date,
    rows: list[dict[str, Any]],
    fieldnames: Sequence[str] | None = None,
    fmt: str = "csv",
) -> GeneratedFile:
    partition = output / "bronze" / source / entity / f"ingest_date={logical_date.isoformat()}"
    extension = "csv" if fmt == "csv" else "ndjson"
    path = partition / f"{source}_{entity}_{logical_date.isoformat()}.{extension}"
    if fmt == "csv":
        if fieldnames is None:
            raise ValueError("fieldnames are required for CSV output")
        count = write_csv(path, rows, fieldnames)
    else:
        count = write_jsonl(path, rows)
    manifest = write_manifest(path, source=source, entity=entity, record_count=count)
    return GeneratedFile(path=path, source=source, entity=entity, record_count=count, checksum=manifest["checksum_sha256"])


def generate(args: argparse.Namespace) -> list[GeneratedFile]:
    generator = RetailGenerator(
        seed=args.seed,
        customers=args.customers,
        orders=args.orders,
        days=args.days,
        events_per_order=args.events_per_order,
    )
    rng = random.Random(args.seed + 1)  # nosec B311
    output = Path(args.output).resolve()
    generated: list[GeneratedFile] = []
    customers: list[dict[str, Any]] | None = None
    products: list[dict[str, Any]] | None = None

    for month in month_starts(generator.start_date, generator.today):
        snapshot_date = min(month_end(month), generator.today)
        customers = generator._customer_snapshot(snapshot_date, customers)
        products = generator._product_snapshot(snapshot_date, products)
        orders, items, payments, returns = generator._orders_for_month(month, customers, products)

        if args.dirty_rate > 0:
            orders, dirty_orders = inject_dirty_rows(orders, args.dirty_rate, rng, "orders")
            items, dirty_items = inject_dirty_rows(items, args.dirty_rate, rng, "order_items")
            print(f"  injected {dirty_orders} dirty orders and {dirty_items} dirty order items", file=sys.stderr)

        generated.append(
            emit(output, source="crm", entity="customers", logical_date=snapshot_date, rows=customers, fieldnames=CUSTOMER_FIELDS)
        )
        generated.append(
            emit(output, source="pim", entity="products", logical_date=snapshot_date, rows=products, fieldnames=PRODUCT_FIELDS)
        )
        generated.append(
            emit(output, source="oms", entity="orders", logical_date=snapshot_date, rows=orders, fieldnames=ORDER_FIELDS)
        )
        generated.append(
            emit(output, source="oms", entity="order_items", logical_date=snapshot_date, rows=items, fieldnames=ORDER_ITEM_FIELDS)
        )
        generated.append(
            emit(output, source="oms", entity="payments", logical_date=snapshot_date, rows=payments, fieldnames=PAYMENT_FIELDS)
        )
        generated.append(
            emit(output, source="returns", entity="returns", logical_date=snapshot_date, rows=returns, fieldnames=RETURN_FIELDS)
        )
        web_events = generator._web_events_for_month(month, customers, products)
        generated.append(
            emit(output, source="web", entity="web_events", logical_date=snapshot_date, rows=web_events, fmt="ndjson")
        )
        print(
            f"{snapshot_date}: customers={len(customers)} products={len(products)} orders={len(orders)} "
            f"items={len(items)} payments={len(payments)} returns={len(returns)} events={len(web_events)}"
        )

    generated.append(
        emit(
            output,
            source="reference",
            entity="stores",
            logical_date=generator.today,
            rows=generator.stores,
            fieldnames=STORE_FIELDS,
        )
    )
    return generated


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate synthetic retail data for Nexus")
    parser.add_argument("--output", default="data/generated", help="Output directory (default: data/generated)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")
    parser.add_argument("--customers", type=int, default=5_000, help="Number of customers")
    parser.add_argument("--orders", type=int, default=60_000, help="Approximate number of orders")
    parser.add_argument("--days", type=int, default=730, help="Days of history")
    parser.add_argument("--events-per-order", type=int, default=8, help="Web events per order")
    parser.add_argument("--dirty-rate", type=float, default=0.01, help="Fraction of records to corrupt (0-0.1)")
    parser.add_argument("--summary", default="", help="Optional path for a JSON generation summary")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if not 0 <= args.dirty_rate <= 0.1:
        print("--dirty-rate must be between 0 and 0.1", file=sys.stderr)
        return 2
    print(f"Generating synthetic retail data with seed={args.seed} into {args.output}")
    generated = generate(args)
    total_records = sum(item.record_count for item in generated)
    summary = {
        "generated_at": datetime.now(UTC).isoformat(),
        "seed": args.seed,
        "files": len(generated),
        "records": total_records,
        "objects": [
            {
                "path": str(item.path),
                "source": item.source,
                "entity": item.entity,
                "records": item.record_count,
                "checksum": item.checksum,
            }
            for item in generated
        ],
    }
    if args.summary:
        Path(args.summary).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Done: {summary['files']} files, {summary['records']:,} records")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
