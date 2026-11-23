import { describe, expect, it } from "vitest";
import {
  clearChartSearchParams,
  parseChartDays,
  setChartSearchParams,
} from "../../src/features/market/chart-windows";

describe("chart URL state", () => {
  it("restores only whitelisted windows from the URL", () => {
    expect(parseChartDays("1827", "1d")).toBe(1827);
    expect(parseChartDays("365", "1h")).toBe(365);
    expect(parseChartDays("30", "1m")).toBe(30);
    expect(parseChartDays("366", "1h")).toBeUndefined();
    expect(parseChartDays("1828", "1d")).toBeUndefined();
    expect(parseChartDays("365", "1m")).toBeUndefined();
  });

  it("rejects malformed or non-integer day params", () => {
    for (const raw of [undefined, null, "", " 30", "-1", "1.5", "1e3", "abc"])
      expect(parseChartDays(raw, "1d")).toBeUndefined();
  });

  it("writes instrument, period, window and frozen version into the query", () => {
    const params = new URLSearchParams("data_view=jobs");
    setChartSearchParams(params, {
      instrumentId: "601288.SH",
      granularity: "1d",
      days: 1827,
      datasetId: "80652e48-8332-58ec-9c19-260f2e332c66",
    });
    expect(params.get("instrument")).toBe("601288.SH");
    expect(params.get("granularity")).toBe("1d");
    expect(params.get("days")).toBe("1827");
    expect(params.get("dataset_id")).toBe(
      "80652e48-8332-58ec-9c19-260f2e332c66",
    );
    // Unrelated workbench params survive the chart update.
    expect(params.get("data_view")).toBe("jobs");
    expect(params.toString()).toContain("instrument=601288.SH");
  });

  it("drops the frozen version when viewing latest bars", () => {
    const params = new URLSearchParams(
      "instrument=MOCK%3AABC&granularity=1m&days=1&dataset_id=abc",
    );
    setChartSearchParams(params, {
      instrumentId: "MOCK:ABC",
      granularity: "1m",
      days: 7,
    });
    expect(params.get("days")).toBe("7");
    expect(params.has("dataset_id")).toBe(false);
    expect(params.toString()).toContain("instrument=MOCK%3AABC");
  });

  it("clears only chart params when the chart closes", () => {
    const params = new URLSearchParams(
      "instrument=601288.SH&granularity=1d&days=30&dataset_id=abc&data_view=jobs",
    );
    clearChartSearchParams(params);
    expect(params.toString()).toBe("data_view=jobs");
  });
});
