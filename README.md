# India Hotel Revenue Radar — public runner

Public execution code for India hotel revenue vacancy monitoring. **No SQLite state, recipient address, OAuth credential or access token belongs in this repository.** The private repository `atharvakul003-cpu/india-hotel-revenue-radar` retains its independent `radar-state` branch. The UK radar is not used.

## Deployment status

The monitor gate `INDIA_RADAR_MONITOR_ENABLED` remains unset. A manual `probe` fetches public careers pages without state or mail. Private checkout and checkpoint passed; public monitor runs only fetch and checkpoint. The gated private UK email-only workflow handles delivery after a controlled Gmail API test.

Eight of 15 P1 sources have complete hosted probes and quiet baselines in the private state (22 relevant jobs on 18 November 2026). Seven sources remain disabled, including Hyatt because its Taleo API reports 456 India vacancies but exposes only 452 unique requisitions. [Private current state](https://github.com/atharvakul003-cpu/india-hotel-revenue-radar/blob/main/docs/current-state.md).

## Latest private-state verification

On 30 November 2026, the [controlled Atica run](https://github.com/atharvakul003-cpu/india-hotel-revenue-radar-runner/actions/runs/46422605279) passed: private checkout succeeded, the existing baseline remained unchanged, 12 Atica listings were checked, zero new relevant roles and zero alerts were queued, and a new checkpoint was pushed to the private `radar-state` branch. The state assertion confirmed one new complete check, zero sent emails, and zero historical jobs requeued. The one-time workflow was removed after verification. The earlier [403 checkout failure](https://github.com/atharvakul003-cpu/india-hotel-revenue-radar-runner/actions/runs/46421448448) was resolved by correcting the token permissions. Scheduled monitoring and Gmail delivery remain disabled.

## India monitoring + private UK Gmail API bridge

India's public runner fetches and checkpoints vacancies in its own private `radar-state` branch. It never receives Gmail credentials or sends email. The private UK repository hosts a separate, email-only workflow that uses its existing Gmail API OAuth secrets and verified sender, reads India's private outbox, checkpoints the `sending` claim before calling Gmail, and checkpoints the `sent` outcome afterwards. A crash after a possible send is held for review, never replayed automatically. UK hotel monitoring and historical state are separate from this workflow.

The bridge needs one **unavoidable access step**: store a fine-grained token scoped only to `atharvakul003-cpu/india-hotel-revenue-radar` with `Contents: Read and write` as an Actions secret named `INDIA_STATE_REPO_TOKEN` in the **private UK repository**. GitHub does not let one repository read the other repository's Actions secrets. The existing token in the public runner cannot be viewed or copied out of GitHub after creation. Do not paste any token into chat, code, or workflow logs.

The private UK workflow has a one-time manual Gmail API test and a separate two-hour schedule, both gated until validated. Its public India code checkout is pinned to a reviewed commit. The original public SMTP test and email settings were removed; no Gmail credential or personal address is present in this public repository.

## Activation gates

1. Verify the UK OAuth refresh token and sender identity with the private workflow's `preflight` mode; no message is sent.
2. Add the narrowly scoped India state token to the private UK repository's Actions secrets as `INDIA_STATE_REPO_TOKEN`. Keep its value out of code and logs.
3. Run the private workflow in `test` mode; it sends one labelled connection test, checkpoints the private India outbox before and after Gmail accepts it, and proves a repeat invocation does not send again. Confirm arrival at the recipient inbox.
4. Only then enable the public `INDIA_RADAR_MONITOR_ENABLED` and the private `INDIA_MAIL_BRIDGE_ENABLED` variables. The public runner checks India jobs every two hours; the UK bridge checks private India outbox later in each cycle. Preserve the $0 Actions spending block and included compute headroom.

Run local checks with `python -m unittest discover -s tests -v`.
