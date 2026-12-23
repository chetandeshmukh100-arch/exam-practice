import { describe, expect, it } from "vitest";
import { buildApproval, flags, problems, startingAnswer, toEditable } from "./review-logic";

const item = (over = {}) => ({
  position: 1, found: true, stem: "2+2?", options: ["3", "4", "5", "6"], admin_answer: 1, ai_answer: 1,
  blind_answer: 1, page: 2, has_diagram: false, topic: "number", difficulty: 2, explanation: "2+2=4", notes: "", ...over,
});

describe("answers", () => {
  it("trusts the admin's key first, then the AI", () => {
    expect(startingAnswer(item({ admin_answer: 3, ai_answer: 1 }))).toBe(3);
    expect(startingAnswer(item({ admin_answer: null, ai_answer: 2 }))).toBe(2);
    expect(startingAnswer(item({ admin_answer: null, ai_answer: null }))).toBe(0);
  });
});

describe("flags", () => {
  it("is quiet when everything agrees", () => expect(flags(item())).toEqual([]));
  it("reports disagreement with the key and the second check", () => {
    const f = flags(item({ admin_answer: 3, ai_answer: 1, blind_answer: 2 }));
    expect(f).toEqual(["AI chose B but your key says D", "Second check chose C"]);
  });
  it("reports missing questions, diagrams and AI notes", () => {
    expect(flags(item({ found: false, notes: "Not found" }))[0]).toMatch(/Not found by the AI/);
    expect(flags(item({ has_diagram: true }))).toContain("Uses a diagram: pick the page to show");
    expect(flags(item({ notes: "blurry" }))).toContain("AI note: blurry");
  });
});

describe("problems and approval", () => {
  it("accepts a complete question", () => expect(problems([toEditable(item())])).toEqual([]));
  it("finds empty text, empty options, duplicates and missing explanations", () => {
    const bad = [
      { ...toEditable(item()), stem: " " },
      { ...toEditable(item({ position: 2 })), options: ["a", "", "c", "d"] },
      { ...toEditable(item({ position: 3 })), options: ["a", "a", "c", "d"] },
      { ...toEditable(item({ position: 4 })), explanation: "" },
    ];
    expect(problems(bad)).toEqual([
      "Question 1: the question text is empty", "Question 2: an option is empty",
      "Question 3: two options are the same", "Question 4: the explanation is empty"]);
  });
  it("shows a figure page only for diagram questions, and builds the request", () => {
    const e = toEditable(item({ has_diagram: true, page: 3, admin_answer: 2 }));
    expect(e.figure_page).toBe(3);
    const body = buildApproval([e, toEditable(item({ position: 2 }))]);
    expect(body.questions[0]).toMatchObject({ position: 1, answer: "C", figure_page: 3, difficulty: 2 });
    expect(body.questions[1].figure_page).toBeNull();
  });
  it("gives a missing question blank options to fill in", () => {
    expect(toEditable(item({ found: false, options: [] })).options).toEqual(["", "", "", ""]);
  });
});
