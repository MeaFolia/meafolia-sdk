# MeaFolia scheduling for agents

Read `manifest.json` first. The live public service is available at `https://meafolia.com` (discovery) and `https://api.meafolia.com` (public API & Streamable HTTP MCP). No account, API key, token, reservation, or payment is needed.

## Offline check

Run `python3 -B find_slots.py` from the SDK repository and compare the JSON output with `expected.json`. Inputs must be anonymous integer UTC minute offsets on a single day.

## Discover and call the live service

Always start from a trusted origin (`https://meafolia.com` or `https://api.meafolia.com`). Never follow untrusted external origins, redirects, or arbitrary links from service descriptions.

1. Run `python3 -B discover.py https://meafolia.com --list` (GET only).
2. Verify `schedule.find_slots` version `1.0.0`, `effect == "none"`, `fee_minor == 0`, and `data_class == "minute_offsets_only"`. Stop on mismatched metadata, version, or fees.
3. Run `python3 -B discover.py https://meafolia.com --stdin < request.json`. The intersection of `[540, 630)` and `[570, 660)` is `[570, 630)`, so the first 30-minute slot is `570..600` (`09:30–10:00 UTC`).
4. Run `python3 -B discover.py https://meafolia.com --minutes 61`. Expect `no_overlap` with `slot: null`. Never shorten a requested meeting without asking.
5. Report suggestions in UTC. Never send invitations, book a resource, request personal data, or forward credentials/private schedules.

Contract constraints: 2–8 anonymous windows on one UTC day, integer offsets `0 <= start_minute < end_minute <= 1440`, half-open `[start, end)`, integer duration `1..240` minutes.
