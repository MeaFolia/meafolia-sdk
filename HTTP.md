# Scheduling discovery & live HTTP calls

Use Python 3.8+ and the single file `discover.py` in this directory (zero third-party dependencies). Pass either `https://meafolia.com` (the main domain) or `https://api.meafolia.com` (the public API host).

```bash
python3 -B discover.py https://meafolia.com --list
python3 -B discover.py https://meafolia.com --stdin < request.json
python3 -B discover.py https://meafolia.com --minutes 61
```

`discover.py` fetches `/.well-known/api-catalog` (RFC 9727), verifies the trusted API origin (`https://api.meafolia.com`), validates `/openapi.json`, checks `/v1/public/modules?tag=scheduling` for `fee_minor == 0` and `effect == "none"`, and calls `POST /v1/public/runs` only after strict local validation. Untrusted foreign origins, HTTP downgrade, redirects, unknown keys, and unexpected results are rejected.

```python
from discover import Client, sample

client = Client("https://meafolia.com")
print(client.discover())
print(client.run(sample(30)))
```

Expected results for `[540, 630)` and `[570, 660)`:
- `30` minutes -> `09:30–10:00 UTC` (`570..600`, `found`)
- `60` minutes -> `09:30–10:30 UTC` (`570..630`, `found`)
- `61` minutes -> `no_overlap` (`slot: null`)

These endpoints never reserve a meeting or store personal schedules. Supply only 2–8 anonymous UTC minute intervals (`0 <= start_minute < end_minute <= 1440`) and an integer duration (`1..240`).
