import {
  DEFAULT_MODULE,
  DEFAULT_VERSION,
  MeaFoliaClient,
  MeaFoliaError,
  SDK_VERSION,
  findCommonSlot,
  validateSchedulingInput,
  type PublicModuleInfo,
  type SlotResult,
  type TimeWindow,
} from "../src/index.mjs";

const windows: TimeWindow[] = [
  { start_minute: 540, end_minute: 630 },
  { start_minute: 570, end_minute: 660 },
];

const valid = validateSchedulingInput(windows, 30);
const offline: SlotResult = findCommonSlot(valid.windows, valid.duration_minutes);
const client = new MeaFoliaClient("https://meafolia.com", { timeoutMs: 5000 });

async function typeCheck(): Promise<[string, string, string, PublicModuleInfo, SlotResult]> {
  const info: PublicModuleInfo = await client.discover();
  const live: SlotResult = await client.findSlots(windows, 30);
  return [SDK_VERSION, DEFAULT_MODULE, DEFAULT_VERSION, info, live];
}

void offline;
void typeCheck;
void MeaFoliaError;
