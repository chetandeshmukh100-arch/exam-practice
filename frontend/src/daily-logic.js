// Pure helpers for the "daily papers" admin screen.

// The saved setting for a learner and section, or what it would be if switched on now.
export function settingFor(settings, learnerId, exam, section) {
  const saved = settings.find((s) => s.learner_id === learnerId && s.exam === exam && s.section === section);
  if (saved) return saved;
  return { learner_id: learnerId, exam, section: section.id ?? section, enabled: false, questions: null, minutes: null };
}

// Time scaled from the real test, so a shorter paper gets proportionally less time.
export function scaledMinutes(realMinutes, realQuestions, questions) {
  return Math.max(1, Math.round((realMinutes * questions) / realQuestions));
}

export function validateSetting({ questions, minutes }) {
  const q = Number(questions), m = Number(minutes);
  if (!Number.isInteger(q) || q < 1 || q > 100) return "Questions must be 1 to 100.";
  if (!Number.isInteger(m) || m < 1 || m > 180) return "Minutes must be 1 to 180.";
  return "";
}

// How the inbox describes a message's age: today, yesterday, or the date.
export function whenText(iso, now = new Date()) {
  const d = new Date(iso);
  const days = Math.floor((new Date(now.toDateString()) - new Date(d.toDateString())) / 86400000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  return d.toLocaleDateString();
}

// What to tell the admin about a generation request.
export function requestStatus(r) {
  if (r.status === "queued") return { text: "Waiting for the generator to start…", tone: "muted", active: true };
  if (r.status === "running") return { text: "Writing and checking the questions…", tone: "muted", active: true };
  if (r.status === "done") return { text: "Ready and assigned", tone: "ok", active: false };
  return { text: r.error || "Failed", tone: "error", active: false };
}

export const anyActive = (requests) => requests.some((r) => requestStatus(r).active);

// Why the Generate button is disabled, or "" when it can be pressed.
export function generateProblem({ learnerIds, questions, minutes }) {
  if (!learnerIds.length) return "Choose at least one learner.";
  return validateSetting({ questions, minutes });
}
