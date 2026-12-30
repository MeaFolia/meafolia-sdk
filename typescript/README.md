# MeaFolia TypeScript / ESM SDK (`@meafolia/sdk` · `0.1.1`)

Zero-dependency ESM + TypeScript SDK for Node.js 18+ and modern browsers, supporting MeaFolia public RFC 9727 discovery and anonymous UTC scheduling (`schedule.find_slots@1.0.0`). MIT licensed.

## Installation

```bash
npm install @meafolia/sdk
```

## Live API discovery & execution

Pass either `https://meafolia.com` or `https://api.meafolia.com`:

```ts
import { MeaFoliaClient } from "@meafolia/sdk";

const client = new MeaFoliaClient("https://meafolia.com");
const meta = await client.discover();
const res = await client.findSlots(
  [
    { start_minute: 540, end_minute: 630 },
    { start_minute: 570, end_minute: 660 },
  ],
  30
);
console.log(meta.module, res.slot, res.reason);
```

## Offline pure compute

```ts
import { findCommonSlot } from "@meafolia/sdk";

const res = findCommonSlot(
  [
    { start_minute: 540, end_minute: 630 },
    { start_minute: 570, end_minute: 660 },
  ],
  30
);
// { module: "schedule.find_slots", version: "1.0.0",
//   slot: { start_minute: 570, end_minute: 600 }, reason: "found", fee_minor: 0 }
```

## Boundaries & Browser Usage

- Works in Node.js 18+ and modern browsers out of the box (binds `globalThis.fetch` safely to avoid `Illegal invocation` errors).
- HTTPS required for remote hosts, no cookies, no redirects, rejects untrusted foreign origins.
- Accepts only 2–8 anonymous same-UTC-day integer minute windows (`0..1440`) and integer duration (`1..240`).
- Zero fees (`fee_minor: 0`), zero side effects (`effect: "none"`), suggestions only.

## Self-contained tests

```bash
npm test
```
