"use server";

import {
  workspaceAlerts,
  workspaceCommandInstruments,
  workspaceOrders,
  workspaceStrategies,
  type CommandOrder,
} from "../features/auth/server";

export async function searchCommandInstruments(query: string) {
  return workspaceCommandInstruments(query);
}

export type CommandStrategy = { id: string; name: string };
export type CommandAlert = { id: string; title: string; severity: string };

export async function searchCommandWorkspace(query: string): Promise<{
  strategies: CommandStrategy[];
  alerts: CommandAlert[];
  orders: CommandOrder[];
}> {
  const term = query.trim().toLocaleLowerCase();
  if (!term) return { strategies: [], alerts: [], orders: [] };
  const [strategies, alerts, orders] = await Promise.all([
    workspaceStrategies(),
    workspaceAlerts(),
    workspaceOrders(query.trim()),
  ]);
  const match = (value: string) => value.toLocaleLowerCase().includes(term);
  return {
    strategies: strategies.strategies
      .filter((item) => match(item.name) || match(item.strategy_id))
      .slice(0, 5)
      .map((item) => ({ id: item.strategy_id, name: item.name })),
    alerts: alerts.events
      .filter((item) => match(item.title) || match(item.event_id))
      .slice(0, 5)
      .map((item) => ({
        id: item.event_id,
        title: item.title,
        severity: item.severity,
      })),
    orders: orders.slice(0, 5),
  };
}
