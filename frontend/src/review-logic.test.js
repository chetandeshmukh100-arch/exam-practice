import { describe, expect, it } from "vitest";
import { buildApproval, changes, flags, fromSaved, problems, startingAnswer, toEditable } from "./review-logic";

const item = (over = {}) => ({
  position: 1, found: true, stem: "2+2?", options: ["3", "4", "5", "6"], admin_answer: 1, ai_answer: 1,
  blind_answer: 1, page: 2, has_diagram: false, topic: "number", difficulty: 2, explanation: "2+2=4", notes: "", ...over,
});

describe("answers", () => {
  it("trusts the admin's key first, then the AI", () => {
    expect(startingAnswer(item({ admin_answer: 3, ai_answer: 1 }))).toBe(3);
    expect(startingAnswer(item({ admin_answer: null, ai_answer: 2 }))).toBe(2);
    expect(startingAnswer(item({ admin_answer: null, ai_answer: null }))).toBe(null);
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

describe("editing a saved paper", () => {
  const saved = { position: 2, stem: "2+2?", options: ["3", "4", "5", "6"], answer: "B", explanation: "Add.", topic: "number", difficulty: 2, figure_page: null };

  it("turns a saved question into the editable shape", () => {
    expect(fromSaved(saved)).toMatchObject({ position: 2, answer: 1, figure_page: null });
  });

  it("reports nothing when nothing changed", () => {
    const list = [fromSaved(saved)];
    expect(changes(list, list.map((q) => ({ ...q })))).toEqual([]);
  });

  it("names what changed on each question", () => {
    const original = [fromSaved(saved)];
    const edited = [{ ...original[0], answer: 2, options: ["3", "4", "5", "7"], figure_page: 3 }];
    expect(changes(original, edited)).toEqual([{ position: 2, what: ["answer", "text", "figure"] }]);
  });

  it("sends the new answer as a letter", () => {
    const q = { ...fromSaved(saved), answer: 3 };
    expect(buildApproval([q]).questions[0].answer).toBe("D");
  });
});
