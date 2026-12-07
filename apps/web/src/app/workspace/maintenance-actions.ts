"use server";

import {
  mutateWindow,
  workspaceWindows,
  type MaintenanceWindowItem,
} from "../../features/alerts/maintenance-server";

export async function listMaintenanceWindows(): Promise<{
  windows: MaintenanceWindowItem[];
  error: boolean;
}> {
  return workspaceWindows();
}

export async function createMaintenanceWindow(input: {
  name: string;
  reason: string;
  start_at: string;
  end_at: string;
}) {
  return mutateWindow("maintenance-windows", input);
}

export async function disableMaintenanceWindow(windowId: string) {
  if (!/^[a-f0-9-]{36}$/i.test(windowId)) return "invalid";
  return mutateWindow(`maintenance-windows/${windowId}/disable`, {});
}
