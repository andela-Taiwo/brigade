import { describe, expect, it } from "vitest";

import { clock, label, minutes, needs, percent } from "./format";

describe("format", () => {
  it("shows shares as percentages", () => {
    expect(percent(0.5071)).toBe("50.7%");
    expect(percent(1, 0)).toBe("100%");
  });

  it("shows short waits in seconds and longer ones in minutes", () => {
    expect(minutes(0.5)).toBe("30 s");
    expect(minutes(7.105)).toBe("7.1 min");
    expect(minutes(null)).toBe("—");
  });

  it("reads server times as UTC", () => {
    expect(clock("2026-03-02T09:42:00")).toBe("2026-03-02 09:42");
    expect(clock(null)).toBe("—");
  });

  it("turns codes into labels", () => {
    expect(label("out_of_service")).toBe("Out of service");
    expect(label("water_carrier")).toBe("Water carrier");
  });

  it("counts what a call needs", () => {
    expect(needs(["pump", "pump", "aerial"])).toBe("2 × Pump, 1 × Aerial");
    expect(needs([])).toBe("nothing");
  });
});
