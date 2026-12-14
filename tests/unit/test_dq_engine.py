from __future__ import annotations

from pathlib import Path

import pytest
from engine import (
    Rule,
    RuleDefinitionError,
    RuleResult,
    load_rule_directory,
    load_rule_set,
    predicate_for_rule,
    summarize,
)

RULES_DIR = Path(__file__).resolve().parents[2] / "data-engineering" / "validation" / "rules"


def test_all_rule_sets_load_and_ids_are_unique():
    rule_sets = load_rule_directory(RULES_DIR)
    assert len(rule_sets) == 7
    ids = [rule.id for rule_set in rule_sets for rule in rule_set.rules]
    assert len(ids) == len(set(ids))
    for rule_set in rule_sets:
        assert rule_set.table.startswith(("silver.", "gold."))


def test_not_null_predicate():
    rule = Rule.from_dict(
        {"id": "T-1", "name": "id required", "type": "not_null", "column": "order_id", "severity": "critical"}
    )
    predicate = predicate_for_rule(rule)
    assert "order_id IS NOT NULL" in predicate
    assert "trim" in predicate


def test_accepted_values_predicate_escapes_quotes():
    rule = Rule.from_dict(
        {
            "id": "T-2",
            "name": "status accepted",
            "type": "accepted_values",
            "column": "status",
            "values": ["ok", "o'neil"],
            "severity": "high",
        }
    )
    assert "o''neil" in predicate_for_rule(rule)


def test_range_predicate_combines_bounds():
    rule = Rule.from_dict(
        {"id": "T-3", "name": "range", "type": "range", "column": "amount", "min": 0, "max": 10, "severity": "high"}
    )
    assert predicate_for_rule(rule) == "amount >= 0.0 AND amount <= 10.0"


def test_invalid_rule_type_is_rejected():
    with pytest.raises(RuleDefinitionError):
        Rule.from_dict({"id": "T-4", "name": "bad", "type": "magic", "severity": "high"})


def test_rule_file_requires_table(tmp_path):
    path = tmp_path / "bad.yml"
    path.write_text("entity: orders\nrules: []\n", encoding="utf-8")
    with pytest.raises(RuleDefinitionError):
        load_rule_set(path)


def test_summarize_flags_critical_failure():
    results = [
        RuleResult("R1", "critical", "not_null", "critical", "FAIL", 100, 5, 0.95, 1.0, "5 nulls"),
        RuleResult("R2", "medium", "range", "medium", "PASS", 100, 0, 1.0, 1.0, "ok"),
    ]
    report = summarize(results, "orders")
    assert report["overall_status"] == "FAIL"
    assert report["critical_failures"] == 1
    assert report["rules_failed"] == 1


def test_summarize_warn_for_non_critical_failure():
    results = [RuleResult("R1", "medium", "range", "medium", "FAIL", 100, 1, 0.99, 1.0, "1 out of range")]
    report = summarize(results, "orders")
    assert report["overall_status"] == "WARN"
