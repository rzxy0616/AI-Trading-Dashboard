"""Conservative paper-trading primitives. No network calls and no live execution."""
from __future__ import annotations

from datetime import datetime, timezone


FEE_RATE = 0.02  # conservative placeholder fee assumption; clearly recorded in paper fills
MAX_POSITION_FRACTION = 0.06
MAX_OPEN_POSITIONS = 5
MIN_PRICE = 0.01
MAX_PRICE = 0.99


def _number(value, default=0.0):
    try:
        result = float(value)
        return result if result == result and abs(result) != float("inf") else default
    except (TypeError, ValueError):
        return default


def assess_outcome(item: dict) -> dict:
    """Describe market conditions only; never invent a fair probability or edge."""
    price = _number(item.get("market_price", item.get("price")))
    volume = _number(item.get("volume_24h"))
    liquidity = _number(item.get("liquidity"))
    spread = _number(item.get("spread"), -1)
    flags = []
    if not MIN_PRICE <= price <= MAX_PRICE:
        flags.append("价格无效或接近极端")
    if liquidity < 1000:
        flags.append("流动性偏低")
    if volume < 1000:
        flags.append("24小时成交量偏低")
    if spread >= 0 and spread > 0.05:
        flags.append("买卖价差偏大")
    if not flags:
        flags.append("基础流动性条件通过")
    tier = "高" if liquidity >= 100000 else "中" if liquidity >= 10000 else "低"
    return {
        **item,
        "market_price": round(price, 6),
        "implied_probability_pct": round(price * 100, 2),
        "liquidity_tier": tier,
        "risk_flags": flags,
        "analysis_status": "观察",
        "decision": "不自动交易",
        "independent_probability": None,
        "estimated_edge": None,
        "order_authorized": False,
    }


def validate_paper_buy(ledger: dict, market: dict, notional: float) -> tuple[bool, str]:
    account = ledger.get("account", {})
    cash = _number(account.get("cash"))
    starting = _number(account.get("starting_cash"))
    price = _number(market.get("market_price"))
    notional = _number(notional, -1)
    positions = ledger.get("positions", [])
    if not MIN_PRICE <= price <= MAX_PRICE:
        return False, "价格必须在 0.01 至 0.99 之间"
    if notional <= 0:
        return False, "模拟下单金额必须大于 0"
    if len(positions) >= MAX_OPEN_POSITIONS:
        return False, "达到最大模拟持仓数量"
    if starting <= 0 or notional > starting * MAX_POSITION_FRACTION:
        return False, "单笔金额超过初始资金的 6% 上限"
    fee = notional * FEE_RATE
    if notional + fee > cash:
        return False, "模拟现金不足（含手续费）"
    return True, "模拟风控检查通过"


def simulate_buy(ledger: dict, market: dict, notional: float) -> tuple[dict, str]:
    """Apply a paper-only fill to a ledger object; caller must explicitly request it."""
    allowed, reason = validate_paper_buy(ledger, market, notional)
    if not allowed:
        return ledger, reason
    price = _number(market["market_price"])
    fee = round(notional * FEE_RATE, 6)
    quantity = round(notional / price, 6)
    now = datetime.now(timezone.utc).isoformat()
    account = ledger["account"]
    account["cash"] = round(_number(account["cash"]) - notional - fee, 6)
    ledger.setdefault("positions", []).append({
        "question": market.get("question", "Unknown market"),
        "outcome": market.get("outcome", "Unknown"),
        "quantity": quantity,
        "entry_price": price,
        "current_price": price,
        "cost_basis": round(notional + fee, 6),
        "unrealized_pnl": 0.0,
        "opened_at": now,
        "paper_only": True,
    })
    ledger.setdefault("trades", []).append({
        "timestamp": now,
        "question": market.get("question", "Unknown market"),
        "outcome": market.get("outcome", "Unknown"),
        "side": "PAPER_BUY",
        "price": price,
        "quantity": quantity,
        "notional": round(notional, 6),
        "fee": fee,
        "status": "SIMULATED",
        "paper_only": True,
    })
    return ledger, "模拟成交已记账；未发送任何真实订单"
