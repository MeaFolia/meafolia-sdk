# MeaFolia Python SDK (`meafolia` · `0.1.1`)

Zero-dependency Python 3.8+ SDK for MeaFolia public RFC 9727 discovery and anonymous UTC scheduling (`schedule.find_slots@1.0.0`). MIT licensed.

## Installation

```bash
pip install meafolia
```

## Live API discovery & execution

Pass either `https://meafolia.com` (main domain) or `https://api.meafolia.com` (public API origin):

```python
from meafolia import MeaFoliaClient

client = MeaFoliaClient("https://meafolia.com")
info = client.discover()
res = client.find_slots(
    [{"start_minute": 540, "end_minute": 630}, {"start_minute": 570, "end_minute": 660}],
    duration_minutes=30,
)
print(info.module, res.slot, res.reason)
# schedule.find_slots TimeWindow(start_minute=570, end_minute=600) found
```

## Offline pure compute

```python
from meafolia import TimeWindow, find_common_slot

res = find_common_slot(
    [TimeWindow(540, 630), TimeWindow(570, 660)],
    duration_minutes=30,
)
print(res.to_dict())
```

## Security, proxy & privacy boundaries

- Enforces HTTPS for remote origins (no redirects, no cookies, no embedded credentials); rejects untrusted foreign hosts.
- Supports controlled HTTPS proxy tunneling via `HTTPS_PROXY` / `https_proxy` (respecting `NO_PROXY`) or `MeaFoliaClient(..., proxy_url="http://proxy:port")`.
- Accepts only 2–8 anonymous same-UTC-day integer minute windows (`0..1440`) and integer duration (`1..240`). Never send names, emails, calendar files, or tokens.
- Read-only suggestions only: `fee_minor == 0`, `effect == "none"`, no bookings or invitations created.
