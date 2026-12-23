import { describe, expect, it } from "vitest";
import { scaledMinutes, settingFor, validateSetting, whenText } from "./daily-logic";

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
