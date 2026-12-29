# MeaFolia TypeScript / ESM SDK (`@meafolia/sdk` · `0.1.0-preview.4`)

零第三方依赖，原生支持 Node.js 18+ 与现代浏览器，提供完整 `.d.ts` TypeScript 类型声明。

> **状态说明**：`package.json` 已标记 `"private": true`，处于本地预览与集成验收阶段，尚未发布到 npm。

## 离线纯计算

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

## 连接 MeaFolia 公开服务（RFC 9727 自动发现）

```ts
import { MeaFoliaClient } from "@meafolia/sdk";

const client = new MeaFoliaClient("https://api.meafolia.com");
const meta = await client.discover();
const res = await client.findSlots(
  [
    { start_minute: 540, end_minute: 630 },
    { start_minute: 570, end_minute: 660 },
  ],
  30
);
```

## 运行测试

```bash
node --test sdk/typescript/tests/sdk.test.mjs
```
