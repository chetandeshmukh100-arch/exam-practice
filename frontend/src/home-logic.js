// Pure helpers for the learner's home screen.

const SUBJECTS = {
  maths: "Mathematical reasoning",
  thinking: "Thinking skills",
  reading: "Reading",
  writing: "Writing",
};

// Sections are free text on uploaded papers, so unknown ones keep their own name.
export function subject(section = "") {
  const id = section.trim().toLowerCase();
  if (SUBJECTS[id]) return { id, name: SUBJECTS[id] };
  return { id: "other", name: id ? id[0].toUpperCase() + id.slice(1) : "Practice" };
}

export const isFinished = (p) => p.attempt_status === "submitted" || p.attempt_status === "expired";

export const percent = (part, whole) => (whole > 0 ? Math.round((part / whole) * 100) : 0);

// Papers still to do (a started one first, its clock is running) and finished ones.
export function groupPapers(papers) {
  const todo = papers.filter((p) => !isFinished(p))
    .sort((a, b) => (b.attempt_status === "in_progress") - (a.attempt_status === "in_progress"));
  return { todo, done: papers.filter(isFinished) };
}

export function averagePercent(done) {
  if (!done.length) return null;
  return Math.round(done.reduce((sum, p) => sum + percent(p.score, p.question_count), 0) / done.length);
}
