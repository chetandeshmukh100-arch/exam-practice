import { describe, expect, it } from "vitest";
import { averagePercent, groupPapers, percent, subject } from "./home-logic";

const paper = (id, attempt_status, score = null) => ({ id, attempt_status, score, question_count: 10 });

describe("subject", () => {
  it("names known sections and keeps unknown ones", () => {
    expect(subject("maths")).toEqual({ id: "maths", name: "Mathematical reasoning" });
    expect(subject("vocabulary")).toEqual({ id: "other", name: "Vocabulary" });
    expect(subject("")).toEqual({ id: "other", name: "Practice" });
  });
});

describe("groupPapers", () => {
  it("puts the started paper first and separates finished ones", () => {
    const { todo, done } = groupPapers([paper(1, null), paper(2, "in_progress"), paper(3, "submitted", 7), paper(4, "expired", 2)]);
    expect(todo.map((p) => p.id)).toEqual([2, 1]);
    expect(done.map((p) => p.id)).toEqual([3, 4]);
  });
});

describe("scores", () => {
  it("averages finished papers", () => {
    expect(averagePercent([])).toBeNull();
    expect(averagePercent([paper(3, "submitted", 7), paper(4, "expired", 2)])).toBe(45);
    expect(percent(1, 0)).toBe(0);
  });
});
