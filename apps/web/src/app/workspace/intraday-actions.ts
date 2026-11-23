"use server";

import { workspaceRequest } from "../../features/auth/workspace-request";
import type {
  FinalizationReport,
  IntradaySnapshot,
} from "../../features/data/intraday-types";

async function error(response: Response | null): Promise<string> {
  if (!response) return "unavailable";
  try {
    return (await response.json()).detail?.code ?? "unavailable";
  } catch {
    return "unavailable";
  }
}

export async function readIntradayFreshness(): Promise<{
  snapshots?: IntradaySnapshot[];
  error?: string;
}> {
  const response = await workspaceRequest(
    "data/collector/intraday/freshness",
    "GET",
  );
  return response?.ok
    ? { snapshots: await response.json() }
    : { error: await error(response) };
}

export async function readIntradayFinalizations(): Promise<{
  reports?: FinalizationReport[];
  error?: string;
}> {
  const response = await workspaceRequest(
    "data/collector/intraday/finalizations",
    "GET",
  );
  return response?.ok
    ? { reports: await response.json() }
    : { error: await error(response) };
}
