"use server";

import {
  mutateSecret,
  workspaceSecrets,
  type SecretItem,
} from "../../features/settings/secrets-server";

export async function listSecrets(): Promise<{
  secrets: SecretItem[];
  error: boolean;
}> {
  return workspaceSecrets();
}

export async function createSecret(input: {
  name: string;
  kind: string;
  value: string;
}) {
  return mutateSecret("secrets", input);
}

export async function rotateSecret(secretId: string, value: string) {
  if (!/^[a-f0-9-]{36}$/i.test(secretId)) return { status: "invalid" };
  return mutateSecret(`secrets/${secretId}/rotate`, { value });
}

export async function testSecret(secretId: string) {
  if (!/^[a-f0-9-]{36}$/i.test(secretId)) return { status: "invalid" };
  return mutateSecret(`secrets/${secretId}/test`, {});
}
