# MeaFolia SDK (`0.1.0`)

Zero-dependency clients and offline pure-compute utilities for MeaFolia's public RFC 9727 discovery and anonymous scheduling capability (`schedule.find_slots@1.0.0`).

- **Live public site**: [https://meafolia.com](https://meafolia.com) · [Developers](https://meafolia.com/developers) · [Module docs](https://meafolia.com/modules/find-slots)
- **Live public API**: `https://api.meafolia.com` (RFC 9727 catalog at `https://meafolia.com/.well-known/api-catalog`)
- **Live remote MCP (Streamable HTTP)**: `https://api.meafolia.com/mcp` (`com.meafolia/scheduling`)
- **Boundaries**: `fee_minor: 0`, `effect: "none"`, `data_class: "minute_offsets_only"`. No accounts, no API keys, no bookings, no invitations, no personal data.

## Quick start (live API via RFC 9727 discovery)

Using Python 3.8+ with zero third-party packages:

```bash
python3 -B discover.py https://meafolia.com --list
python3 -B discover.py https://meafolia.com --stdin < request.json
python3 -B discover.py https://meafolia.com --minutes 61
```

## Quick start (offline pure compute)

```bash
python3 -B find_slots.py
```

```python
from find_slots import find_slots

print(find_slots([{"start_minute": 540, "end_minute": 630},
                  {"start_minute": 570, "end_minute": 660}], 30))
```

## Language SDKs in this repository

- **Python (`python/`)**: `pip install meafolia` — zero-dependency `meafolia` package (`MeaFoliaClient`, `find_common_slot`, `TimeWindow`), see [python/README.md](python/README.md).
- **TypeScript / ESM (`typescript/`)**: `npm install @meafolia/sdk` — zero-dependency `@meafolia/sdk` for Node.js 18+ and browsers, see [typescript/README.md](typescript/README.md).
- **MCP Registry**: `com.meafolia/scheduling` (`https://api.meafolia.com/mcp`).
- **Skills**: `npx skills add MeaFolia/skills`.
- **Agents**: start at [AGENTS.md](AGENTS.md), [manifest.json](manifest.json), and [HTTP.md](HTTP.md).

## License

MIT — see [LICENSE](LICENSE).
