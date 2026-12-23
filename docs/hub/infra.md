---
section: infra
updated: 2026-12-24
verified_commit: 9680674
---

| Component | Where | Address | Notes |
|---|---|---|---|
| Stack | server-brandon-service (5.189.155.78) | /opt/services/trading-bot | rsync từ repo `bot/`, docker compose |
| live bot | container trading-bot-live-1 | - | profile `live`, MODE=live, DB /data/live.db |
| paper v2 | containers trading-bot-paper-signal-1, trading-bot-paper-committee-1 | - | profile `paper2`, MODE=paper, STRATEGY=v2, DB /data/paper_signal.db, /data/paper_committee.db; start: `docker compose --profile paper2 up -d --build paper-signal paper-committee` |
| dashboard | container trading-bot-dashboard-1 | 127.0.0.1:8090, edge :8080 | trang đăng nhập + cookie phiên ký HMAC (7 ngày) |
| Volume | docker volume trading-bot_data | /data | SQLite mỗi bot |
| Edge | Caddy `/opt/edge/caddy-sites/trading-bot.caddy` | trade.brandondev.online | repo server-services |
| SNI | /opt/stalwart-mail/proxy/nginx.conf | :443 → 127.0.0.1:8444 | repo stalwart-mail |
| DNS | iNET wildcard | *.brandondev.online | không cần record riêng |
| Binance key | IP whitelist 5.189.155.78 | - | Reading + Futures, rút tiền tắt |
| paper Polymarket | dev-brandon, container trading-bot-paperx-paperx-1 | /var/www/workspace/trading-bot/.worktrees/feat/paper-polymarket/bot | profile `paperx`, project `trading-bot-paperx`, volume `trading-bot-paperx_data` (px_fair.db, px_cheap.db), 160 MB RAM, mạng bridge mặc định; `.env` (600) chỉ có DISCORD_WEBHOOK_URL. Chạy ở dev-brandon vì chỉ cần API công khai; Binance chặn IP dev-brandon nên các nhánh paper Binance ở lại server production |
## Deploy
```bash
rsync -az --delete --exclude .venv --exclude data --exclude .env --exclude __pycache__ bot/ server-brandon-service:/opt/services/trading-bot/
ssh server-brandon-service 'cd /opt/services/trading-bot && docker compose --profile live up -d --build && docker compose up -d --build dashboard'
```

## Rollback
```bash
ssh server-brandon-service 'cd /opt/services/trading-bot && docker compose --profile live stop live'
git checkout <previous-sha> -- bot && rsync -az --delete --exclude .venv --exclude data --exclude .env bot/ server-brandon-service:/opt/services/trading-bot/
```
Dừng bot không đóng vị thế: SL/TP vẫn nằm trên sàn.

## Health
https://trade.brandondev.online/health → 200 `ok` = đang chạy; `/` chuyển tới `/login` khi chưa đăng nhập

## Paper Polymarket (dev-brandon)
```bash
ssh dev-brandon 'cd /var/www/workspace/trading-bot/.worktrees/feat/paper-polymarket && git fetch -q origin main && git checkout -q --detach origin/main && cd bot && docker compose -p trading-bot-paperx --profile paperx up -d --build paperx'
ssh dev-brandon 'docker logs --tail 20 trading-bot-paperx-paperx-1'          # xem lượt quét gần nhất
ssh dev-brandon 'docker compose -p trading-bot-paperx --profile paperx stop paperx'   # dừng; dữ liệu nằm trong volume
```
Sao lưu dữ liệu paper production trước khi bật lại ngày 2026-12-24: `server-brandon-service:~/backups/trading-bot-20261224/data.tgz`.

