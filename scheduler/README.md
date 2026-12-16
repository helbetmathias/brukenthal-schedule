# Cloudflare scheduler

The scheduled-only Worker requests a check of the school PDFs. GitHub Actions handles parsing, publishing and notifications. The Worker has no HTTP endpoint.

1. Run `node --test scheduler/worker.test.mjs` with Node 22 or later. These tests mock GitHub.
2. For a fork, change the repository URL in the Worker and test. Deploy `worker.mjs` as a module Worker without a public route.
3. Store a fine-grained GitHub token as a Worker **secret** named `GITHUB_TOKEN`. Restrict it to this repository with Actions read/write. Track its expiry and replace it before it expires. Never commit it or use a personal CLI session token.
4. Configure one hourly Cron Trigger, `23 * * * *` (UTC). The Worker checks Europe/Bucharest time and dispatches at 00, 03, 06, 09, 12, 15, 18 and 21 on weekdays and every hour on weekends. It sends `force: false` so unchanged PDFs skip parsing.
5. Verify an accepted dispatch in Worker logs and a successful manual-event run of Update Schedule on main before relying on the daily 05:47 Bucharest backup. Forks without a Worker should use the GitHub schedules below for frequent checks. A successful dispatch alone does not confirm a successful scrape.

For rollback, restore the original GitHub schedules (`23 */4 * * 1-5` and `23 * * * 0,6`, both Europe/Bucharest), remove the Cloudflare trigger and revoke the dedicated token.
