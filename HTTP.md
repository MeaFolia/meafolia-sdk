# Scheduling discovery from a fresh project

Use Python 3.8+ and the single file `discover.py` in this directory. The operator supplies `ORIGIN` for a running test service. The public preview has no hosted default endpoint.

```bash
python3 -B discover.py "$ORIGIN" --list
python3 -B discover.py "$ORIGIN" --stdin < request.json
python3 -B discover.py "$ORIGIN" --minutes 61
```

The client gets the linkset at `/.well-known/api-catalog`, checks the description at `/openapi.json`, queries `/v1/public/modules?tag=scheduling` and verifies the exact version, price and effect. It accepts a numeric loopback URL over HTTP for local testing or a trusted HTTPS origin. It sends a request to `/v1/public/runs` only after local validation. Links to other origins, redirects, unknown keys and unexpected results stop the call.

```python
import os
from discover import Client, sample

client = Client(os.environ["ORIGIN"])
print(client.discover())
print(client.run(sample(30)))
```

The first answer is 09:30–10:00 UTC. Sixty minutes fit exactly. Sixty-one returns `no_overlap`. These examples never reserve a meeting. Keep all test input synthetic. No account information, dates, email addresses or identities belong here.
