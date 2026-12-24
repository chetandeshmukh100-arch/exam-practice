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

// Score by topic, weakest first. Questions without a topic are left out.
export function byTopic(questions) {
  const topics = new Map();
  for (const q of questions) {
    if (!q.topic) continue;
    const t = topics.get(q.topic) || { topic: q.topic, right: 0, total: 0 };
    t.total += 1;
    if (q.correct) t.right += 1;
    topics.set(q.topic, t);
  }
  return [...topics.values()].sort((a, b) => a.right / a.total - b.right / b.total || b.total - a.total);
}

export function outcome(q) {
  if (q.correct) return "Correct";
  return q.selected === null || q.selected === undefined ? "Not answered" : "Incorrect";
}
