# GMGN read-only integration

This dashboard integrates the official GMGN Agent API through the official `gmgn-cli`.

## Current scope
- Read-only trending market snapshots for Solana, BSC, and Base.
- Five-minute scheduled refresh (GitHub Actions best-effort scheduling).
- Output: `data/gmgn_latest.json`.
- No swap, order, wallet signing, private key, or live execution commands are used.
- GMGN snapshots are market observations, not independent fair-value probabilities and not trade recommendations.

## API key
The workflow uses the official public demo key only for connectivity testing when the repository secret `GMGN_API_KEY` is absent. The demo key is not a production credential. To use a personal GMGN API key, add it in the repository's Settings → Secrets and variables → Actions as `GMGN_API_KEY`. Never put API keys or private keys in source files, commits, chat, or logs.

GMGN documents read-only market queries as requiring an API key; swap/trading features require additional private-key credentials. This project intentionally does not configure those trading credentials.
