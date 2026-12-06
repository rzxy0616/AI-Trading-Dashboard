"""Free multi-chain public DEX scanner powered by GeckoTerminal. Read-only; no wallet or orders."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

API = "https://api.geckoterminal.com/api/v2/networks/trending_pools"
OUT = Path("data/multichain_latest.json")
USER_AGENT = "ODDS-Agent-Free-Multichain-Scanner/1.0"


def number(value):
    try:
        result = float(value or 0)
        return result if result == result and abs(result) != float("inf") else 0.0
    except (TypeError, ValueError):
        return 0.0


def included_index(included):
    return {(item.get("type"), item.get("id")): item.get("attributes", {})
            for item in included or [] if isinstance(item, dict)}


def normalize_pool(pool, included):
    if not isinstance(pool, dict):
        return None
    attrs = pool.get("attributes") or {}
    relationships = pool.get("relationships") or {}
    base_ref = ((relationships.get("base_token") or {}).get("data") or {})
    base = included.get((base_ref.get("type"), base_ref.get("id")), {})
    pool_id = str(pool.get("id") or "")
    network = pool_id.split("_", 1)[0] if "_" in pool_id else "unknown"
    address = str(base.get("address") or (base_ref.get("id") or "").split("_", 1)[-1]).strip()
    symbol = str(base.get("symbol") or "").strip()[:40]
    name = str(base.get("name") or symbol).strip()[:90]
    if not address or not symbol:
        return None

    volume = attrs.get("volume_usd") or {}
    changes = attrs.get("price_change_percentage") or {}
    transactions = attrs.get("transactions") or {}
    tx1h = transactions.get("h1") or {}
    price = number(attrs.get("base_token_price_usd"))
    liquidity = number(attrs.get("reserve_in_usd"))
    volume_1h = number(volume.get("h1"))
    change_1h = number(changes.get("h1"))
    flags = []
    if liquidity < 10000:
        flags.append("流动性低于 $10,000")
    if volume_1h < 5000:
        flags.append("1小时成交量低于 $5,000")
    created = attrs.get("pool_created_at")
    if created:
        try:
            age_hours = (datetime.now(timezone.utc) - datetime.fromisoformat(created.replace("Z", "+00:00"))).total_seconds() / 3600
            if age_hours < 24:
                flags.append("新池（不足24小时）")
        except (TypeError, ValueError):
            pass
    if not flags:
        flags.append("基础流动性阈值通过；未进行合约安全审计")

    pool_address = pool_id.split("_", 1)[-1]
    return {
        "chain": network,
        "address": address,
        "symbol": symbol,
        "name": name,
        "price_usd": price,
        "volume_1h_usd": volume_1h,
        "liquidity_usd": liquidity,
        "price_change_1h_pct": change_1h,
        "buys_1h": int(number(tx1h.get("buys"))),
        "sells_1h": int(number(tx1h.get("sells"))),
        "market_cap_usd": number(attrs.get("market_cap_usd") or attrs.get("fdv_usd")),
        "pool_address": pool_address,
        "pool_url": f"https://www.geckoterminal.com/{network}/pools/{pool_address}",
        "risk_flags": flags,
        "paper_only": True,
    }


def fetch_payload():
    request = Request(
        API + "?include=base_token,quote_token,network&duration=1h&page=1",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json;version=20230302"},
    )
    with urlopen(request, timeout=35) as response:
        return json.loads(response.read().decode("utf-8"))


def build_snapshot(payload, timestamp=None):
    timestamp = timestamp or datetime.now(timezone.utc).isoformat()
    included = included_index(payload.get("included"))
    rows = payload.get("data") or []
    tokens = [item for item in (normalize_pool(row, included) for row in rows) if item]
    tokens.sort(key=lambda item: (item["volume_1h_usd"], item["liquidity_usd"]), reverse=True)
    networks = sorted({item["chain"] for item in tokens})
    return {
        "provider": "GeckoTerminal Public API",
        "mode": "READ_ONLY_PAPER_ONLY",
        "timestamp": timestamp,
        "status": "success" if tokens else "empty",
        "chains_requested": ["all_supported_networks"],
        "chains_scanned": networks,
        "pools_received": len(rows),
        "tokens": tokens[:60],
        "errors": [],
        "safety": {
            "live_trading_enabled": False,
            "wallet_connected": False,
            "private_key_loaded": False,
            "swap_commands_enabled": False,
            "paper_trading_only": True,
        },
        "logs": [
            {"timestamp": timestamp, "message": f"免费多链扫描完成：GeckoTerminal 返回 {len(rows)} 个热门池，整理 {len(tokens)} 个代币，覆盖 {len(networks)} 条链。"},
            {"timestamp": timestamp, "message": "数据来自公开 DEX 行情；风险标签仅为流动性、成交量和新池提示，不是合约安全审计。"},
            {"timestamp": timestamp, "message": "未连接钱包、未读取私钥、未调用 Swap；模拟交易仅在当前浏览器本地记录。"},
        ],
    }


def main():
    timestamp = datetime.now(timezone.utc).isoformat()
    try:
        payload = build_snapshot(fetch_payload(), timestamp)
    except Exception as exc:
        payload = {
            "provider": "GeckoTerminal Public API",
            "mode": "READ_ONLY_PAPER_ONLY",
            "timestamp": timestamp,
            "status": "error",
            "chains_requested": ["all_supported_networks"],
            "chains_scanned": [],
            "pools_received": 0,
            "tokens": [],
            "errors": [type(exc).__name__],
            "safety": {"live_trading_enabled": False, "wallet_connected": False,
                       "private_key_loaded": False, "swap_commands_enabled": False,
                       "paper_trading_only": True},
            "logs": [{"timestamp": timestamp, "message": "免费多链行情暂时不可用；未生成虚假行情，请稍后重试。"}],
        }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Public multi-chain status={payload['status']}; chains={len(payload['chains_scanned'])}; tokens={len(payload['tokens'])}")


if __name__ == "__main__":
    main()
