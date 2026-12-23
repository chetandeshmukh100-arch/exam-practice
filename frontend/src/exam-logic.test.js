import { describe, expect, it } from "vitest";
import { clockOffsetMs, enqueue, formatClock, questionStatus, reviewSummary, secondsLeft } from "./exam-logic";

describe("clock", () => {
  it("uses server time, not the device clock", () => {
    const client = Date.parse("2026-01-01T10:00:00Z");
    const offset = clockOffsetMs("2026-01-01T10:05:00Z", client); // device is 5 min slow
    expect(secondsLeft("2026-01-01T10:15:00Z", offset, client)).toBe(600);
  });
  it("never goes below zero", () => {
    expect(secondsLeft("2026-01-01T10:00:00Z", 0, Date.parse("2026-01-01T11:00:00Z"))).toBe(0);
  });
  it("formats minutes and seconds", () => {
    expect(formatClock(605)).toBe("10:05");
    expect(formatClock(0)).toBe("0:00");
    expect(formatClock(-4)).toBe("0:00");
  });
});

describe("palette and review", () => {
  const qs = [
    { position: 1, selected: 0, flagged: false },
    { position: 2, selected: null, flagged: false },
    { position: 3, selected: 2, flagged: true },
  ];
  it("classifies questions", () => {
    expect(qs.map(questionStatus)).toEqual(["answered", "unanswered", "flagged"]);
  });
  it("lists unanswered and flagged for the review page", () => {
    expect(reviewSummary(qs)).toEqual({ unanswered: [2], flagged: [3] });
  });
});

describe("outbox", () => {
  it("merges consecutive saves for the same question", () => {
    let box = enqueue([], { questionId: 1, body: { selected: 0, seconds_add: 3 } });
    box = enqueue(box, { questionId: 1, body: { selected: 2, seconds_add: 4 } });
    expect(box).toHaveLength(1);
    expect(box[0].body).toEqual({ selected: 2, flagged: undefined, seconds_add: 7 });
  });
  it("keeps different questions separate and in order", () => {
    let box = enqueue([], { questionId: 1, body: { seconds_add: 1 } });
    box = enqueue(box, { questionId: 2, body: { seconds_add: 1 } });
    expect(box.map((b) => b.questionId)).toEqual([1, 2]);
  });
});
