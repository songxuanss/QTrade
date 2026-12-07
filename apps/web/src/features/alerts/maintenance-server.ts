import "server-only";
import { workspaceRequest } from "../auth/workspace-request";

export type MaintenanceWindowItem = {
  window_id: string;
  name: string;
  reason: string;
  start_at: string;
  end_at: string;
  enabled: boolean;
  created_at: string;
};

export async function workspaceWindows() {
  try {
    const response = await workspaceRequest("maintenance-windows");
    if (!response?.ok)
      return { windows: [] as MaintenanceWindowItem[], error: true };
    const data = await response.json();
    if (!Array.isArray(data?.windows))
      return { windows: [] as MaintenanceWindowItem[], error: true };
    return { windows: data.windows as MaintenanceWindowItem[], error: false };
  } catch {
    return { windows: [] as MaintenanceWindowItem[], error: true };
  }
}

export async function mutateWindow(path: string, body: unknown) {
  const response = await workspaceRequest(path, "POST", body);
  if (response?.ok) return "success";
  if (response?.status === 403) return "denied";
  if (response?.status === 400 || response?.status === 422) return "invalid";
  return "error";
}
