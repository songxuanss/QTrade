import "server-only";
import { workspaceRequest } from "../auth/workspace-request";

export type SecretItem = {
  secret_id: string;
  name: string;
  kind: string;
  version: number;
  hint: string;
  created_at: string;
  updated_at: string;
  last_test_status: "passed" | "failed" | "unavailable" | null;
  last_test_at: string | null;
  last_test_detail: string | null;
};

export async function workspaceSecrets() {
  try {
    const response = await workspaceRequest("secrets");
    if (!response?.ok) return { secrets: [] as SecretItem[], error: true };
    const data = await response.json();
    if (!Array.isArray(data?.secrets))
      return { secrets: [] as SecretItem[], error: true };
    return { secrets: data.secrets as SecretItem[], error: false };
  } catch {
    return { secrets: [] as SecretItem[], error: true };
  }
}

export async function mutateSecret(
  path: string,
  body: unknown,
): Promise<{ status: string; secret?: SecretItem }> {
  const response = await workspaceRequest(path, "POST", body);
  if (response?.ok) {
    const data = await response.json().catch(() => null);
    return {
      status: "success",
      secret: (data ?? undefined) as SecretItem | undefined,
    };
  }
  if (response?.status === 403) return { status: "denied" };
  if (response?.status === 400 || response?.status === 422)
    return { status: "invalid" };
  if (response?.status === 409) return { status: "conflict" };
  if (response?.status === 404) return { status: "missing" };
  return { status: "error" };
}
