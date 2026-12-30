export interface TimeWindow {
  start_minute: number;
  end_minute: number;
}

export interface SchedulingInput {
  windows: TimeWindow[];
  duration_minutes: number;
}

export interface PublicModuleInfo {
  module: string;
  version: string;
  tag: string;
  operation: "runPublic";
  data_class: "minute_offsets_only";
  effect: "none";
  fee_minor: 0;
  title?: string;
  publisher?: string;
}

export interface SlotResult {
  module: string;
  version: string;
  slot: TimeWindow | null;
  reason: "found" | "no_overlap";
  fee_minor: 0;
}

export interface MeaFoliaClientOptions {
  apiOrigin?: string | null;
  timeoutMs?: number;
  fetchImpl?: typeof fetch;
}

export interface FindSlotsOptions {
  module?: string;
  version?: string;
  verifyDiscovery?: boolean;
}

export declare const SDK_VERSION: string;
export declare const DEFAULT_MODULE: string;
export declare const DEFAULT_VERSION: string;

export declare class MeaFoliaError extends Error {
  readonly code: string;
  readonly status: number | null;
  readonly retryable: boolean;
  readonly retryAfter: number | null;
  constructor(
    code: string,
    options?: { status?: number | null; retryable?: boolean; retryAfter?: number | null }
  );
}

export declare function validateSchedulingInput(
  windows: TimeWindow[],
  durationMinutes: number
): SchedulingInput;

export declare function findCommonSlot(
  windows: TimeWindow[],
  durationMinutes: number
): SlotResult;

export declare class MeaFoliaClient {
  readonly origin: string;
  readonly apiOrigin: string;
  constructor(origin: string, options?: MeaFoliaClientOptions);
  listModules(tag?: string): Promise<PublicModuleInfo[]>;
  discover(options?: { module?: string; version?: string }): Promise<PublicModuleInfo>;
  findSlots(
    windows: TimeWindow[],
    durationMinutes: number,
    options?: FindSlotsOptions
  ): Promise<SlotResult>;
}
