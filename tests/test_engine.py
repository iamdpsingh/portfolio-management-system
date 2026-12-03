import copy
from decimal import Decimal

import pytest

from platform_portfolio.engine import analyze


def fill(id, side, quantity, price, fee="1", symbol="SYN", currency="USD"):
    return {
        "id": "fill" + id,
        "action": "fill",
        "fill": {
            "execution_id": id,
            "symbol": symbol,
            "currency": currency,
            "side": side,
            "quantity": quantity,
            "price": price,
            "fee": fee,
            "timestamp": "2026-01-01T00:00:00Z",
        },
    }


def test_cash_position_average_realized_short_flip_and_retries(example):
    analyze(example)
    buy = fill("a", "buy", "5", "100")
    assert analyze(buy)["result"]["cash_change"] == "-501"
    analyze(fill("b", "buy", "5", "120"))
    p = analyze({"action": "snapshot"})["state"]["positions"]["SYN"]
    assert p["quantity"] == "10" and p["average_cost"] == "110"
    r = analyze(fill("c", "sell", "12", "130"))["result"]
    assert (
        r["position"]["quantity"] == "-2"
        and r["position"]["average_cost"] == "130"
        and r["realized_pnl_net_fee"] == "199"
    )
    r = analyze(fill("d", "buy", "1", "120"))["result"]
    assert r["realized_pnl_net_fee"] == "9" and r["position"]["quantity"] == "-1"
    analyze(fill("e", "buy", "1", "120"))
    assert analyze({"action": "snapshot"})["state"]["positions"]["SYN"]["average_cost"] == "0"
    assert analyze(buy)["duplicate"]
    assert analyze({**buy, "id": "different_command"})["result"]["duplicate_execution"]
    bad = copy.deepcopy(buy)
    bad["id"] = "conflict"
    bad["fill"]["price"] = "101"
    with pytest.raises(ValueError):
        analyze(bad)


def test_split_dividend_valuation_and_stale_fx(example):
    analyze(example)
    analyze(fill("a", "buy", "5", "100", "0"))
    analyze({"id": "split", "action": "split", "symbol": "SYN", "factor": "2"})
    assert analyze({"action": "snapshot"})["state"]["positions"]["SYN"]["average_cost"] == "50"
    assert (
        analyze({"id": "dividend", "action": "dividend", "symbol": "SYN", "per_share": "1"})[
            "result"
        ]["cash_change"]
        == "10"
    )
    query = {
        "action": "value",
        "base_currency": "USD",
        "known_at": "2026-01-01T00:01:00Z",
        "max_age_seconds": 120,
        "fx": {"USD": "1"},
        "marks": [
            {
                "symbol": "SYN",
                "price": "55",
                "timestamp": "2026-01-01T00:00:00Z",
                "available_at": "2026-01-01T00:00:00Z",
                "citation": "synthetic mark",
            }
        ],
    }
    assert analyze(query)["equity"] == "1060"
    for change in [
        {"fx": {"USD": "2"}},
        {"known_at": "2026-01-02T00:00:00Z"},
        {"marks": query["marks"] * 2},
    ]:
        with pytest.raises(ValueError):
            analyze({**query, **change})
    with pytest.raises(ValueError):
        analyze({"id": "bad_split", "action": "split", "symbol": "SYN", "factor": "0"})
    with pytest.raises(ValueError):
        analyze(fill("b", "buy", "1", "100", currency="EUR"))
    with pytest.raises(ValueError):
        analyze(fill("b", "bad", "1", "100"))
    with pytest.raises(ValueError):
        analyze({"id": "bad", "action": "bad"})


def test_repeating_average_cost_survives_later_fill_and_restart(example):
    analyze(example)
    analyze(fill("a", "buy", "1", "100", "0"))
    analyze(fill("b", "buy", "2", "101", "0"))
    analyze(fill("c", "sell", "1", "102", "0"))
    state = analyze({"action": "snapshot"})["state"]
    assert state["positions"]["SYN"]["quantity"] == "2" and abs(
        Decimal(state["positions"]["SYN"]["average_cost"]) - Decimal(302) / 3
    ) < Decimal("1e-25")
