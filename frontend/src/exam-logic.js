// Pure helpers for the exam screen, kept separate so they can be unit tested.

export function clockOffsetMs(serverNowIso, clientNowMs) {
  return Date.parse(serverNowIso) - clientNowMs;
}

export function secondsLeft(deadlineIso, offsetMs, clientNowMs) {
  const left = (Date.parse(deadlineIso) - (clientNowMs + offsetMs)) / 1000;
  return Math.max(0, Math.ceil(left));
}

export function formatClock(totalSeconds) {
  const s = Math.max(0, Math.floor(totalSeconds));
  const m = Math.floor(s / 60);
  const sec = String(s % 60).padStart(2, "0");
  return `${m}:${sec}`;
}

export function questionStatus(q) {
  if (q.flagged) return "flagged";
  return q.selected === null || q.selected === undefined ? "unanswered" : "answered";
}

export function reviewSummary(questions) {
  const unanswered = [];
  const flagged = [];
  for (const q of questions) {
    if (q.selected === null || q.selected === undefined) unanswered.push(q.position);
    if (q.flagged) flagged.push(q.position);
  }
  return { unanswered, flagged };
}

export const LETTERS = "ABCDEFGH";

// Merge a queued save into the outbox: seconds add up, latest selection/flag wins.
export function enqueue(outbox, item) {
  const last = outbox[outbox.length - 1];
  if (last && last.questionId === item.questionId) {
    last.body = {
      selected: item.body.selected ?? last.body.selected,
      flagged: item.body.flagged ?? last.body.flagged,
      seconds_add: (last.body.seconds_add || 0) + (item.body.seconds_add || 0),
    };
    return outbox;
  }
  return [...outbox, item];
}
