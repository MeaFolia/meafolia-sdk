# MeaFolia SDK · offline preview

Find the first shared meeting time without a network request. This preview uses synthetic UTC minute offsets and never books an appointment.

Run `python3 find_slots.py` from the repository root with Python 3.8 or later. Compare the output with `expected.json`. The two windows 09:00–10:30 and 09:30–11:00 yield 09:30–10:00 UTC. Change the duration to 61 minutes to obtain `no_overlap`.

```python
from find_slots import find_slots
print(find_slots([{"start_minute": 540, "end_minute": 630},
                  {"start_minute": 570, "end_minute": 660}], 30))
```

The OpenAPI file and catalog document a proposed public contract. The example host is deliberately non-routable. No hosted service or package registry release is implied. Supply only 2–8 time ranges on one UTC day and a duration of 1–240 minutes. Do not send names, contacts or calendar files.

## Agent preview 0.1.0-preview.4

Start at [AGENTS.md](AGENTS.md). Use [the manifest](manifest.json) to distinguish the SDK preview from the scheduling rule and the versioned static specification. This preview adds an independent Python [discovery client](discover.py). No running service is bundled with this SDK repository. If the operator provides a trusted test origin, follow [the HTTP guide](HTTP.md). Keep using the offline example when no origin is supplied.
