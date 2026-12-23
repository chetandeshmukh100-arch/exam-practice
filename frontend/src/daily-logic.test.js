import { describe, expect, it } from "vitest";
import { anyActive, generateProblem, requestStatus, scaledMinutes, settingFor, validateSetting, whenText } from "./daily-logic";

describe("daily settings", () => {
  const saved = [{ learner_id: 3, exam: "selective", section: "maths", enabled: true, questions: 15, minutes: 17 }];

  it("finds the saved setting or reports it as switched off", () => {
    expect(settingFor(saved, 3, "selective", "maths").enabled).toBe(true);
    const none = settingFor(saved, 4, "selective", "maths");
    expect(none).toMatchObject({ learner_id: 4, section: "maths", enabled: false });
  });

  it("scales the time from the real test", () => {
    expect(scaledMinutes(40, 35, 15)).toBe(17);
    expect(scaledMinutes(40, 40, 15)).toBe(15);
    expect(scaledMinutes(40, 35, 1)).toBe(1);
  });

  it("rejects silly numbers", () => {
    expect(validateSetting({ questions: 15, minutes: 17 })).toBe("");
    expect(validateSetting({ questions: 0, minutes: 17 })).toMatch(/Questions/);
    expect(validateSetting({ questions: 15, minutes: 500 })).toMatch(/Minutes/);
    expect(validateSetting({ questions: "x", minutes: 10 })).toMatch(/Questions/);
  });

  it("says how old a message is", () => {
    const now = new Date("2026-03-10T15:00:00");
    expect(whenText("2026-03-10T01:00:00", now)).toBe("today");
    expect(whenText("2026-03-09T23:00:00", now)).toBe("yesterday");
  });
});

describe("generate requests", () => {
  it("describes each stage", () => {
    expect(requestStatus({ status: "queued" }).active).toBe(true);
    expect(requestStatus({ status: "running" }).text).toMatch(/Writing/);
    expect(requestStatus({ status: "done" })).toMatchObject({ tone: "ok", active: false });
    expect(requestStatus({ status: "failed", error: "Only 3 of 5 passed" })).toMatchObject({ text: "Only 3 of 5 passed", tone: "error" });
    expect(requestStatus({ status: "failed", error: "" }).text).toBe("Failed");
  });

  it("keeps polling only while something is still going", () => {
    expect(anyActive([{ status: "done" }, { status: "failed" }])).toBe(false);
    expect(anyActive([{ status: "done" }, { status: "running" }])).toBe(true);
    expect(anyActive([])).toBe(false);
  });

  it("explains why the button is disabled", () => {
    expect(generateProblem({ learnerIds: [], questions: 15, minutes: 17 })).toMatch(/learner/);
    expect(generateProblem({ learnerIds: [3], questions: 0, minutes: 17 })).toMatch(/Questions/);
    expect(generateProblem({ learnerIds: [3], questions: 15, minutes: 17 })).toBe("");
  });
});
