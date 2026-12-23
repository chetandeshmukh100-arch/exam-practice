import { LETTERS } from "./exam-logic";

export const isMiss = (q) => !q.correct;

// "You chose B: 44. The correct answer is E: 88."
export function describeMiss(q) {
  const show = (i) => (q.options[i] === LETTERS[i] ? LETTERS[i] : `${LETTERS[i]}: ${q.options[i]}`);
  const right = `The correct answer is ${show(q.correct_index)}.`;
  if (q.selected === null || q.selected === undefined) return `You did not answer this question. ${right}`;
  return `You chose ${show(q.selected)}. ${right}`;
}

// Questions to learn from, in order: wrong first by position, unanswered included.
export function missed(questions) {
  return questions.filter(isMiss).map((q) => q.position);
}
