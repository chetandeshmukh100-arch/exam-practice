// Pure helpers for the "review what the AI read" screen.
export const LETTERS = "ABCDEF";

// Which answer should start selected: the admin's typed key is the truth; fall back to the AI's.
export function startingAnswer(item) {
  if (item.admin_answer !== null && item.admin_answer !== undefined) return item.admin_answer;
  return item.ai_answer ?? null; // no answer from anyone: the admin must pick one
}

export function toEditable(item) {
  const options = item.options.length >= 2 ? [...item.options] : ["", "", "", ""];
  return {
    position: item.position, found: item.found, stem: item.stem, options,
    answer: startingAnswer(item), explanation: item.explanation, topic: item.topic,
    difficulty: item.difficulty,
    figure_page: item.has_diagram && item.page ? item.page : null,
    ai_answer: item.ai_answer, blind_answer: item.blind_answer, admin_answer: item.admin_answer,
    has_diagram: item.has_diagram, notes: item.notes,
  };
}

// Things worth a second look, shown as badges.
export function flags(item) {
  const out = [];
  if (!item.found) out.push("Not found by the AI: type it in from the page");
  const key = item.admin_answer;
  if (key !== null && item.ai_answer !== null && key !== item.ai_answer)
    out.push(`AI chose ${LETTERS[item.ai_answer]} but your key says ${LETTERS[key]}`);
  if (item.blind_answer !== null && item.ai_answer !== null && item.blind_answer !== item.ai_answer)
    out.push(`Second check chose ${LETTERS[item.blind_answer]}`);
  if (item.has_diagram) out.push("Uses a diagram: pick the page to show");
  if (item.notes && item.found) out.push(`AI note: ${item.notes}`);
  return out;
}

// What must be fixed before approving. Empty list = ready.
export function problems(items) {
  const out = [];
  for (const q of items) {
    const n = q.position;
    if (!q.stem.trim()) out.push(`Question ${n}: the question text is empty`);
    const opts = q.options.map((o) => o.trim());
    if (opts.some((o) => !o)) out.push(`Question ${n}: an option is empty`);
    else if (new Set(opts).size !== opts.length) out.push(`Question ${n}: two options are the same`);
    if (q.answer === null || q.answer === undefined) out.push(`Question ${n}: choose the correct answer`);
    if (!q.explanation.trim()) out.push(`Question ${n}: the explanation is empty`);
  }
  return out;
}

export function buildApproval(items) {
  return {
    questions: items.map((q) => ({
      position: q.position, stem: q.stem.trim(), options: q.options.map((o) => o.trim()),
      answer: LETTERS[q.answer], explanation: q.explanation.trim(), topic: q.topic,
      difficulty: Number(q.difficulty), figure_page: q.figure_page || null,
    })),
  };
}

// An already-approved question, as the edit screen holds it.
export function fromSaved(item) {
  return {
    position: item.position, stem: item.stem, options: [...item.options],
    answer: LETTERS.indexOf(item.answer), explanation: item.explanation, topic: item.topic,
    difficulty: item.difficulty, figure_page: item.figure_page ?? null,
  };
}

// Which questions differ from what is saved: [{ position, what: ["answer", "text"] }].
export function changes(original, edited) {
  const out = [];
  edited.forEach((q, i) => {
    const o = original[i];
    const what = [];
    if (q.answer !== o.answer) what.push("answer");
    if (q.stem !== o.stem || q.options.some((x, k) => x !== o.options[k])) what.push("text");
    if (q.explanation !== o.explanation) what.push("explanation");
    if (q.topic !== o.topic || Number(q.difficulty) !== Number(o.difficulty)) what.push("topic");
    if ((q.figure_page || null) !== (o.figure_page || null)) what.push("figure");
    if (what.length) out.push({ position: q.position, what });
  });
  return out;
}
