from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from scripts.paper_engine import assess_outcome

API = "https://gamma-api.polymarket.com/markets?active=true&closed=false&limit=500&order=volume24hr&ascending=false"
OUT = Path("data/latest.json")
USER_AGENT = "Polymarket-Paper-Dashboard/1.1"


def as_list(value):
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return []
    return []


def main():
    req = Request(API, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=25) as response:
        rows = json.loads(response.read().decode("utf-8"))
    if not isinstance(rows, list):
        raise ValueError("Gamma API response was not a list")

    markets = []
    for row in rows:
        outcomes = as_list(row.get("outcomes"))
        prices = as_list(row.get("outcomePrices"))
        if len(outcomes) != 2 or len(prices) != 2:
            continue
        try:
            volume = float(row.get("volume24hr") or 0)
            liquidity = float(row.get("liquidity") or 0)
            price_values = [float(prices[0]), float(prices[1])]
        except (TypeError, ValueError):
            continue
        for outcome, price in zip(outcomes, price_values):
            if not 0.01 <= price <= 0.99:
                continue
            item = {
                "question": str(row.get("question") or "Untitled market"),
                "outcome": str(outcome),
                "market_price": price,
                "volume_24h": round(volume, 2),
                "liquidity": round(liquidity, 2),
                "spread": row.get("spread"),
                "end_date": row.get("endDate"),
                "market_id": str(row.get("id") or ""),
            }
            markets.append(assess_outcome(item))

    markets.sort(key=lambda item: (item["volume_24h"], item["liquidity"]), reverse=True)
    timestamp = datetime.now(timezone.utc).isoformat()
    payload = {
        "mode": "PAPER_ONLY_NO_ORDER_EXECUTION",
        "timestamp": timestamp,
        "markets_received": len(rows),
        "binary_outcomes_normalized": len(markets),
        "markets": markets[:50],
        "logs": [
            {"timestamp": timestamp, "message": f"公开市场扫描完成：获取 {len(rows)} 个市场，整理 {len(markets)} 个二元结果，展示成交量靠前的 50 项。"},
            {"timestamp": timestamp, "message": "已运行流动性与风险标记；独立概率模型尚未校准，因此所有市场均为观察，不产生自动买卖信号。"},
            {"timestamp": timestamp, "message": "模拟风控引擎已加入：单笔上限为初始资金 6%，最多 5 个持仓，模拟手续费按 2% 保守估算；本轮未生成模拟成交。"},
            {"timestamp": timestamp, "message": "真实钱包连接、私钥访问和真实订单执行均关闭。"},
        ],
        "safety": {
            "live_trading_enabled": False,
            "wallet_connected": False,
            "private_keys_required": False,
            "automatic_orders_enabled": False,
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(payload['markets'])} analyzed display rows from {len(rows)} Gamma markets.")


if __name__ == "__main__":
    main()
