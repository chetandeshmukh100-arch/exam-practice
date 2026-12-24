import { describe, expect, it } from "vitest";
import { byTopic, describeMiss, missed, outcome } from "./summary-logic";

const q = (over = {}) => ({ position: 1, options: ["40", "44", "48", "64", "88"], selected: 1, correct_index: 4, correct: false, ...over });

describe("describeMiss", () => {
  it("names the wrong choice and the right answer", () => {
    expect(describeMiss(q())).toBe("You chose B: 44. The correct answer is E: 88.");
  });
  it("handles an unanswered question", () => {
    expect(describeMiss(q({ selected: null }))).toBe("You did not answer this question. The correct answer is E: 88.");
  });
  it("shows just the letter for scanned-paper options", () => {
    expect(describeMiss(q({ options: ["A", "B", "C", "D"], selected: 0, correct_index: 2 }))).toBe("You chose A. The correct answer is C.");
  });
});

describe("missed", () => {
  it("lists wrong and unanswered questions in order", () => {
    const qs = [q({ position: 1, correct: true }), q({ position: 2 }), q({ position: 3, selected: null }), q({ position: 4, correct: true })];
    expect(missed(qs)).toEqual([2, 3]);
  });
  it("is empty when everything is right", () => expect(missed([q({ correct: true })])).toEqual([]));
});

describe("byTopic", () => {
  it("counts each topic, weakest first, skipping blank topics", () => {
    const qs = [q({ topic: "number", correct: true }), q({ topic: "number" }), q({ topic: "shape" }), q({ topic: "" })];
    expect(byTopic(qs)).toEqual([{ topic: "shape", right: 0, total: 1 }, { topic: "number", right: 1, total: 2 }]);
  });
});

describe("outcome", () => {
  it("tells wrong from unanswered", () => {
    expect([q({ correct: true }), q(), q({ selected: null })].map(outcome)).toEqual(["Correct", "Incorrect", "Not answered"]);
  });
});
