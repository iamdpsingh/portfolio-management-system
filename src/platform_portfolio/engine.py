"""Exact signed fills, cash, average cost, realized P&L and explicit FX valuations."""

import os
from decimal import Decimal

from .common import num, obj, precision, rows, stamp, text
from .store import Store

INITIAL = {"cash": {}, "positions": {}, "executions": {}, "realized_pnl": {}, "events": []}


def transition(state, c):
    action = c["action"]
    if action == "cash":
        currency = text(c["currency"], 3)
        amount = num(c["amount"])
        state["cash"][currency] = str(Decimal(state["cash"].get(currency, "0")) + amount)
        return {"currency": currency, "balance": state["cash"][currency]}
    if action == "split":
        symbol = text(c["symbol"])
        factor = num(c["factor"], minimum=0)
        if factor <= 0 or symbol not in state["positions"]:
            raise ValueError("Known position and positive split required")
        p = state["positions"][symbol]
        p["quantity"] = str(Decimal(p["quantity"]) * factor)
        p["average_cost"] = str(Decimal(p["average_cost"]) / factor)
        return p
    if action == "dividend":
        symbol = text(c["symbol"])
        per = num(c["per_share"], minimum=0)
        p = state["positions"][symbol]
        amount = Decimal(p["quantity"]) * per
        currency = p["currency"]
        state["cash"][currency] = str(Decimal(state["cash"].get(currency, "0")) + amount)
        return {"cash_change": str(amount), "currency": currency}
    if action != "fill":
        raise ValueError("Unknown portfolio action")
    f = c["fill"]
    obj(f, ["execution_id", "symbol", "currency", "side", "quantity", "price", "fee", "timestamp"])
    identity = text(f["execution_id"])
    symbol = text(f["symbol"])
    currency = text(f["currency"], 3)
    quantity = num(f["quantity"], minimum=0)
    price = num(f["price"], minimum=0)
    fee = num(f["fee"], minimum=0)
    stamp(f["timestamp"])
    if min(quantity, price) <= 0 or f["side"] not in {"buy", "sell"}:
        raise ValueError("Positive signed fill required")
    if identity in state["executions"]:
        if state["executions"][identity] != f:
            raise ValueError("Conflicting execution")
        return {"execution_id": identity, "duplicate_execution": True}
    previous = state["positions"].get(
        symbol, {"quantity": "0", "average_cost": "0", "currency": currency}
    )
    if previous["currency"] != currency:
        raise ValueError("Immutable instrument currency")
    old = Decimal(previous["quantity"])
    average = Decimal(previous["average_cost"])
    signed = quantity * (1 if f["side"] == "buy" else -1)
    new = old + signed
    realized = num("0")
    if old == 0 or old * signed > 0:
        new_average = (abs(old) * average + quantity * price) / (abs(old) + quantity)
    else:
        closed = min(abs(old), quantity)
        realized = closed * (price - average) * (1 if old > 0 else -1)
        new_average = num("0") if new == 0 else average if old * new > 0 else price
    cash_change = -signed * price - fee
    state["cash"][currency] = str(Decimal(state["cash"].get(currency, "0")) + cash_change)
    state["positions"][symbol] = {
        "quantity": str(new),
        "average_cost": str(new_average),
        "currency": currency,
    }
    state["realized_pnl"][currency] = str(
        Decimal(state["realized_pnl"].get(currency, "0")) + realized - fee
    )
    state["executions"][identity] = f
    state["events"].append(
        {
            "execution_id": identity,
            "cash_change": str(cash_change),
            "realized_pnl_net_fee": str(realized - fee),
        }
    )
    return {
        "execution_id": identity,
        "position": state["positions"][symbol],
        "cash_change": str(cash_change),
        "realized_pnl_net_fee": str(realized - fee),
    }


@precision
def analyze(request):
    obj(
        request,
        ["action"],
        [
            "id",
            "expected_revision",
            "currency",
            "amount",
            "fill",
            "symbol",
            "factor",
            "per_share",
            "marks",
            "fx",
            "base_currency",
            "known_at",
            "max_age_seconds",
        ],
    )
    store = Store(os.environ.get("PORTFOLIO_ROOT", ".local/portfolio"), 51, INITIAL)
    if request["action"] == "snapshot":
        return store.snapshot()
    if request["action"] == "value":
        from datetime import datetime

        state = store.snapshot()["state"]
        known = stamp(request["known_at"])
        base = text(request["base_currency"], 3)
        fx = {
            code: num(value, minimum=0)
            for code, value in obj(request["fx"], [], request["fx"]).items()
        }
        if fx.get(base) != 1 or any(value <= 0 for value in fx.values()):
            raise ValueError("Positive FX units base-per-local, base=1 required")
        marks = {}
        for m in rows(request["marks"], maximum=1000, empty=True):
            obj(m, ["symbol", "price", "available_at", "timestamp", "citation"])
            symbol = text(m["symbol"])
            num(m["price"], minimum=0)
            timestamp = stamp(m["timestamp"])
            available = stamp(m["available_at"])
            text(m["citation"], 2048)
            if (
                symbol in marks
                or available < timestamp
                or max(timestamp, available) > known
                or (
                    datetime.fromisoformat(known.replace("Z", "+00:00"))
                    - datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                ).total_seconds()
                > num(request["max_age_seconds"], minimum=0)
            ):
                raise ValueError("Duplicate/unavailable/stale mark")
            marks[symbol] = m
        total = num("0")
        values = []
        for currency, amount in state["cash"].items():
            total += Decimal(amount) * fx[currency]
        for symbol, p in state["positions"].items():
            quantity = Decimal(p["quantity"])
            if quantity == 0:
                continue
            mark = marks[symbol]
            value = quantity * num(mark["price"]) * fx[p["currency"]]
            total += value
            values.append(
                {"symbol": symbol, "base_value": str(value), "mark_citation": mark["citation"]}
            )
        return {"base_currency": base, "equity": str(total), "positions": values}
    return store.apply(request, transition)
