# NSE trigger (Cloudflare Worker)

Starts the **NSE clean update** workflow (`.github/workflows/nse-update.yml`) on GitHub at exact times. GitHub's own schedule is best effort and has started runs hours late; Cloudflare's Cron Triggers fire on the minute. GitHub's schedule stays as a backup (owner's decision, 2026-12-30).

| Cron (UTC) | IST | Run | What the workflow does |
|---|---|---|---|
| `30 14 * * 1-5` | 20:00 weekdays | `evening` | `lake nse-update --if-published`: a file NSE has not posted yet only warns |
| `30 17 * * 1-5` | 23:00 weekdays | `late` | `lake nse-update`: a missing file fails the run |
| `40 3 1 * *` | 09:10 on the 1st | `holidays` | `lake nse-holidays` |

The schedule lives in `wrangler.json` and `src/constants.ts` (`CRON_RUNS`); a test fails if they differ.

## How it works

At each cron the Worker calls GitHub's [create a workflow dispatch event](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event) API for `nse-update.yml` on `main`, with the input `run`. It tries three times (waiting 2 s, then 4 s) when GitHub is down or rate-limits, and stops at once on an error a retry cannot fix (a bad token, a wrong workflow name). Every attempt logs one JSON line (`trigger.dispatch.succeeded`, `.retrying`, `.failed`, with the run, status and error code); a failure also marks the invocation failed in Cloudflare's dashboard. The token is never logged.

## One-time setup (owner, on the Mac)

**Deploy only after this change is released to `main`.** The Worker starts the workflow on `main`, and until the release `main`'s workflow has no `run` input: GitHub would reject every dispatch (`GITHUB_REJECTED`), and `main`'s old schedule would be the only thing running.

1. **Create the GitHub token**: GitHub → Settings → Developer settings → Fine-grained personal access tokens → Generate new token.
   - Repository access: *Only select repositories* → `project-oracle-denarius`.
   - Permissions: *Actions: Read and write* (GitHub adds *Metadata: Read-only* itself). Nothing else.
   - Expiration: the token in use (created 2026-12-30) has none, by the owner's choice; review at the Phase 1 close. Use a new token for this repository; don't share one with other projects.
2. **Sign in to Cloudflare**: run every command below from this folder (`infra/cloudflare/nse-trigger`), where `wrangler.json` is; `pnpm exec wrangler login` (opens the browser).
3. **Store the token as a secret**: `pnpm exec wrangler secret put GITHUB_DISPATCH_TOKEN`, then paste the token when asked. The first time, Wrangler offers to create the Worker: answer yes. It goes straight to Cloudflare; it is never written to a file or to git.
4. **Deploy** from this folder: `pnpm worker:deploy` (not `pnpm deploy`, which is pnpm's own command). The output lists the three schedules.
5. **Check**: Cloudflare dashboard → Workers → `oracle-denarius-nse-trigger` → Settings → Trigger events lists the three crons. Watch a run live with `pnpm worker:logs` a few minutes before 20:00 or 23:00 IST.

The first scheduled run after a deploy is the test: check that it appears under Actions on GitHub within a minute or two of its time. (A local `wrangler dev --test-scheduled` run cannot see the secret stored in Cloudflare, and writing the token into a local file is not allowed, so it is not used.)

## Noticing a failure

A failed trigger shows in Cloudflare's dashboard and Workers Logs, and nobody is notified, so two things cover it:

- **The backup.** GitHub's own schedule still runs every weekday (00:13 IST, best effort), so a failed trigger delays the update rather than losing it.
- **The token** has no expiry (owner's decision, 2026-12-30), so it will not lapse. A revoked or changed token shows as `GITHUB_AUTH_FAILED` in the Worker's logs, and the backup keeps the lake updated meanwhile.

## Rotating the token

To replace the token (for example at the Phase 1 review, or if it leaks): create a new one as in step 1, run step 3 again (it replaces the old secret), and delete the old token on GitHub. If the token ever leaks, do the same at once.
