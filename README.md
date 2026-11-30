# India Hotel Revenue Radar — public runner

Public execution code for India hotel revenue vacancy monitoring. **No SQLite state, recipient address, OAuth credential or access token belongs in this repository.** The private repository `atharvakul003-cpu/india-hotel-revenue-radar` retains its independent `radar-state` branch. The UK radar is not used.

## Deployment status

The monitor gate `INDIA_RADAR_MONITOR_ENABLED` and delivery gate `INDIA_RADAR_DELIVERY_ENABLED` are intentionally unset. A manual `probe` fetches public careers pages without state or mail. Private checkout and checkpoint have passed; scheduled alerts still require a real Gmail connection test.

Eight of 15 P1 sources have complete hosted probes and quiet baselines in the private state (22 relevant jobs on 18 November 2026). Seven sources remain disabled, including Hyatt because its Taleo API reports 456 India vacancies but exposes only 452 unique requisitions. [Private current state](https://github.com/atharvakul003-cpu/india-hotel-revenue-radar/blob/main/docs/current-state.md).

## Latest private-state verification

On 30 November 2026, the [controlled Atica run](https://github.com/atharvakul003-cpu/india-hotel-revenue-radar-runner/actions/runs/46422605279) passed: private checkout succeeded, the existing baseline remained unchanged, 12 Atica listings were checked, zero new relevant roles and zero alerts were queued, and a new checkpoint was pushed to the private `radar-state` branch. The state assertion confirmed one new complete check, zero sent emails, and zero historical jobs requeued. The one-time workflow was removed after verification. The earlier [403 checkout failure](https://github.com/atharvakul003-cpu/india-hotel-revenue-radar-runner/actions/runs/46421448448) was resolved by correcting the token permissions. Scheduled monitoring and Gmail delivery remain disabled.

## Next: Gmail SMTP App Password

The UK radar has an existing OAuth setup, but GitHub does not reveal its Actions secret values. The UK repository and its running workflow are left unchanged. For India, use a separate Gmail App Password instead of a new Google Cloud OAuth client. Two-Step Verification is required on the sending Gmail account; some managed or Advanced Protection accounts do not offer App Passwords.

Create a dedicated App Password named `India Revenue Radar` in [Google Account App Passwords](https://myaccount.google.com/apppasswords). Store the 16-character value in this **public runner** repository under Settings → Secrets and variables → Actions → New repository secret:

| Secret | Value |
| --- | --- |
| `INDIA_RADAR_SMTP_APP_PASSWORD` | Dedicated Gmail App Password; never the normal account password |
| `INDIA_RADAR_SENDER` | The Gmail address that generated the App Password |
| `INDIA_RADAR_RECIPIENT` | The address where India alerts should arrive |

Do not paste any secret into chat, code, issues or workflow logs. Do not add these secrets to the UK repository. The runner uses `smtp.gmail.com:587` with STARTTLS and prefers the India SMTP App Password if configured; its existing OAuth sender remains available as a fallback. A dedicated App Password can be revoked without disturbing the UK OAuth sender.

After all three secrets are configured, manually run **Actions → India Gmail connection test → Run workflow** once. This standalone test checks out the private `radar-state` branch, sends one clearly labelled email (no vacancy), checkpoints a unique test event before and after sending, and reruns the same event to verify it cannot be sent twice. Re-running the workflow after a successful send sends zero further emails. An ambiguous failure is held and will not be retried automatically. Confirm receipt and inspect the workflow result before enabling either gate. The test never enables scheduled monitoring or normal job delivery.

## Private state and delivery setup

1. Create a fine-grained GitHub token restricted to the **one private** repository `atharvakul003-cpu/india-hotel-revenue-radar`, with repository `Contents: Read and write`. Save it only as this public repository's Actions secret `INDIA_STATE_REPO_TOKEN`. The credential can access the private repository's contents; this workflow checks out and updates only `radar-state`. Never print or commit the token. The UK repository is outside the token's scope.
2. Private-state access and the controlled Atica monitor/checkpoint passed on 30 November 2026 with zero queued or sent alerts.
3. Add the three independent India SMTP secrets above. The manual connection test must send exactly one email, prove no replay on its second call, and be confirmed received. Keep the normal `INDIA_RADAR_DELIVERY_ENABLED` gate unset until this is verified.
4. After the connection test, enable `INDIA_RADAR_MONITOR_ENABLED=true` and `INDIA_RADAR_DELIVERY_ENABLED=true` for the two-hour Asia/Kolkata schedule. The private repository's own scheduled monitor remains gated off to avoid duplicate writers.

Only `workflow_dispatch` and `schedule` execute the monitor workflow; the separate mail test is manual only. Untrusted pull requests do not receive secrets. `verify.yml` uses no secrets. Standard GitHub-hosted runners for a public repository do not draw from the account's private-repository included Actions compute allowance.

Run local checks with `python -m unittest discover -s tests -v`.
