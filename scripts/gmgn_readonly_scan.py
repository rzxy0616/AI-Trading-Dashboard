"""Read-only GMGN multi-chain trending scanner. Never submits swaps or reads wallets."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

OUT = Path("data/gmgn_latest.json")
CHAINS = ("sol", "bsc", "base", "eth")
USER_AGENT = "AI-Trading-Dashboard-GMGN-Readonly/1.0"


def now():
    return datetime.now(timezone.utc).isoformat()


def extract_rank(payload):
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    data = payload.get("data", payload)
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("rank", "list", "tokens", "items"):
            value = data.get(key)
            if isinstance(value, list):
                return value
    for key in ("rank", "list", "tokens", "items"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
    return []


def parse_cli_json(stdout):
    text = (stdout or "").strip()
    if not text:
        raise ValueError("GMGN CLI returned empty output")
    # Ignore non-JSON notices; parse the first complete JSON object/array.
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char not in "[{":
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
            return value
        except json.JSONDecodeError:
            continue
    raise ValueError("GMGN CLI output did not contain valid JSON")


def run_command(args, timeout=75, env=None):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=env, check=False)


def normalize_token(row, chain):
    if not isinstance(row, dict):
        return None
    address = str(row.get("address") or "").strip()
    symbol = str(row.get("symbol") or "").strip()[:48]
    if not address or not symbol:
        return None
    def number(key):
        try:
            value = float(row.get(key) or 0)
            return value if value == value and abs(value) != float("inf") else 0.0
        except (TypeError, ValueError):
            return 0.0
    risk_flags = []
    liquidity = number("liquidity")
    price = number("price")
    rug = number("rug_ratio")
    if liquidity < 10000:
        risk_flags.append("流动性低于 $10,000")
    if rug > 0.3:
        risk_flags.append("GMGN rug_ratio 高风险提示")
    if str(row.get("is_honeypot", "")).lower() in ("1", "true", "yes"):
        risk_flags.append("疑似 Honeypot")
    if chain == "sol":
        if row.get("renounced_mint") in (0, "0", False):
            risk_flags.append("Mint 权限未放弃")
        if row.get("renounced_freeze_account") in (0, "0", False):
            risk_flags.append("Freeze 权限未放弃")
    return {
        "chain": chain,
        "address": address,
        "symbol": symbol,
        "name": str(row.get("name") or symbol)[:100],
        "price_usd": price,
        "market_cap_usd": number("market_cap"),
        "liquidity_usd": liquidity,
        "volume_1h_usd": number("volume"),
        "price_change_pct": number("price_change_percent"),
        "price_change_1m_pct": number("price_change_percent1m"),
        "price_change_5m_pct": number("price_change_percent5m"),
        "price_change_1h_pct": number("price_change_percent1h"),
        "swaps_1h": int(number("swaps")),
        "buys_1h": int(number("buys")),
        "sells_1h": int(number("sells")),
        "holders": int(number("holder_count")),
        "smart_money_count": int(number("smart_degen_count")),
        "kol_count": int(number("renowned_count")),
        "rug_ratio": rug,
        "is_honeypot": row.get("is_honeypot"),
        "renounced_mint": row.get("renounced_mint"),
        "renounced_freeze_account": row.get("renounced_freeze_account"),
        "risk_flags": risk_flags or ["基础风险字段未触发阈值；不代表安全"],
        "rank": int(number("rank")),
        "launchpad": str(row.get("launchpad_platform") or row.get("exchange") or "")[:80],
        "gmgn_url": "https://gmgn.ai/",
        "paper_only": True,
    }


def main():
    timestamp = now()
    api_key = os.environ.get("GMGN_API_KEY", "").strip()
    cli = shutil.which("gmgn-cli")
    payload = {
        "provider": "GMGN",
        "mode": "READ_ONLY_PAPER_ONLY",
        "timestamp": timestamp,
        "status": "not_configured",
        "chains_requested": list(CHAINS),
        "chains_scanned": [],
        "tokens": [],
        "errors": [],
        "safety": {
            "live_trading_enabled": False,
            "wallet_connected": False,
            "private_key_loaded": False,
            "swap_commands_enabled": False,
            "paper_trading_only": True,
        },
        "logs": [],
    }
    if not api_key:
        payload["logs"].append({"timestamp": timestamp, "message": "GMGN API Key 尚未配置；只读扫描模块已部署，等待用户在 GitHub Secrets 添加 GMGN_API_KEY。"})
    elif not cli:
        payload["status"] = "cli_missing"
        payload["errors"].append("gmgn-cli 未安装")
    else:
        check = run_command([cli, "config", "--check"], timeout=30)
        if check.returncode != 0:
            configured = run_command([cli, "config", "--apply", api_key], timeout=45)
            if configured.returncode != 0:
                payload["status"] = "auth_error"
                payload["errors"].append("GMGN CLI 配置校验失败；请检查 API Key 权限及 GMGN 服务状态。")
        if payload["status"] != "auth_error":
            payload["status"] = "partial"
            for index, chain in enumerate(CHAINS):
                command = [cli, "market", "trending", "--chain", chain, "--interval", "1h",
                           "--order-by", "volume", "--limit", "30", "--raw"]
                try:
                    result = run_command(command, timeout=75)
                    if result.returncode != 0:
                        payload["errors"].append(f"{chain}: GMGN 查询失败（退出码 {result.returncode}）")
                    else:
                        parsed = parse_cli_json(result.stdout)
                        rows = extract_rank(parsed)
                        normalized = [token for token in (normalize_token(row, chain) for row in rows) if token]
                        payload["tokens"].extend(normalized)
                        if normalized:
                            payload["chains_scanned"].append(chain)
                        else:
                            payload["errors"].append(f"{chain}: API 返回成功，但没有可识别的代币列表")
                except (subprocess.TimeoutExpired, ValueError, OSError) as exc:
                    payload["errors"].append(f"{chain}: {type(exc).__name__}")
                if index < len(CHAINS) - 1:
                    time.sleep(1.5)
            payload["status"] = "success" if len(payload["chains_scanned"]) == len(CHAINS) else ("partial" if payload["chains_scanned"] else "error")
            payload["tokens"].sort(key=lambda token: (token["volume_1h_usd"], token["liquidity_usd"]), reverse=True)
            payload["tokens"] = payload["tokens"][:100]
            payload["logs"].append({"timestamp": timestamp, "message": f"GMGN 只读扫描完成：成功链 {len(payload['chains_scanned'])}/{len(CHAINS)}，标准化代币 {len(payload['tokens'])} 个。"})
    payload["logs"].append({"timestamp": timestamp, "message": "只读取公开行情与风险字段；不连接钱包、不读取私钥、不调用任何 Swap 或订单命令。"})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"GMGN status={payload['status']}; chains={len(payload['chains_scanned'])}; tokens={len(payload['tokens'])}; errors={len(payload['errors'])}")


if __name__ == "__main__":
    main()
