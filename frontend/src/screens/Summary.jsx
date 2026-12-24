import { useEffect, useState } from "react";
import { api } from "../api";
import { LETTERS, formatClock } from "../exam-logic";
import { percent } from "../home-logic";
import { byTopic, describeMiss, missed, outcome } from "../summary-logic";
import { Ring } from "../ui";
import PageViewer from "./PageViewer";
import TimeChart from "./TimeChart";

export default function Summary({ attemptId, onBack }) {
  const [r, setR] = useState(null);
  const [error, setError] = useState("");
  const [onlyMissed, setOnlyMissed] = useState(false);
  const [jump, setJump] = useState(null);
  useEffect(() => {
    api(`/api/attempts/${attemptId}/result`).then(setR).catch((e) => setError(e.message));
  }, [attemptId]);
  // Scroll after the render, so a question hidden by the filter exists first.
  useEffect(() => {
    if (jump === null) return;
    document.getElementById(`q${jump}`)?.scrollIntoView();
    setJump(null);
  }, [jump]);

  if (error) return <p className="notice">{error} <button onClick={onBack}>Back</button></p>;
  if (!r) return <p className="center">Loading…</p>;

  const toLearn = missed(r.questions);
  const topics = byTopic(r.questions);
  const answered = r.questions.filter((q) => q.selected !== null).length;
  const allowed = r.minutes_allowed * 60;
  const shown = onlyMissed ? r.questions.filter((q) => !q.correct) : r.questions;
  const pick = (n) => { if (r.questions[n - 1]?.correct) setOnlyMissed(false); setJump(n); };

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>{r.paper_title}</h1>
          <p>{toLearn.length > 0
            ? `${toLearn.length} question${toLearn.length === 1 ? "" : "s"} to learn from. Each one is explained below.`
            : "Every question was correct. Well done!"}</p>
          {r.status === "expired" && <p>Time ran out before the paper was submitted.</p>}
        </div>
        <button onClick={onBack}>Back to papers</button>
      </section>

      <div className="rings">
        <div className="card ring-card">
          <h3>Score</h3><Ring percent={percent(r.score, r.total)} label="Score" color="#147a46" />
          <span className="muted">{r.score} of {r.total} correct</span>
        </div>
        <div className="card ring-card">
          <h3>Answered</h3><Ring percent={percent(answered, r.total)} label="Answered" color="#2547d0" />
          <span className="muted">{answered} of {r.total} questions</span>
        </div>
        <div className="card ring-card">
          <h3>Time used</h3><Ring percent={percent(Math.min(r.seconds_used, allowed), allowed)} label="Time used" color="#8a5cf0" />
          <span className="muted">{formatClock(r.seconds_used)} of {r.minutes_allowed}:00</span>
        </div>
      </div>

      <div className="card">
        <h2>Where the time went</h2>
        <TimeChart questions={r.questions} onPick={pick} />
      </div>

      {topics.length > 1 && (
        <div className="card">
          <h2>By topic</h2>
          <ul className="topics">
            {topics.map((t) => (
              <li key={t.topic}>
                <span>{t.topic}</span>
                <span className="meter"><span style={{ width: `${percent(t.right, t.total)}%` }} /></span>
                <span>{t.right} of {t.total}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="row">
        <h2>Your answers</h2>
        {toLearn.length > 0 && (
          <div className="segmented" role="group" aria-label="Which questions to show">
            <button aria-pressed={!onlyMissed} onClick={() => setOnlyMissed(false)}>All ({r.total})</button>
            <button aria-pressed={onlyMissed} onClick={() => setOnlyMissed(true)}>To learn from ({toLearn.length})</button>
          </div>
        )}
      </div>
      {shown.map((q) => (
        <div id={`q${q.position}`} className={`card question ${q.correct ? "right" : "wrong"}`} key={q.position}>
          <div className="row">
            <h3>Question {q.position}</h3>
            <span className="row">
              <span className="muted">{formatClock(q.seconds)}</span>
              <span className={`chip ${q.correct ? "good" : q.selected === null ? "quiet" : "bad"}`}>{outcome(q)}</span>
            </span>
          </div>
          {q.explanation && <p className="stem">{q.stem}</p>}
          {q.figure_page && <PageViewer paperId={r.paper_id} count={r.page_count} only={[q.figure_page]} />}
          <ul className="plain">
            {q.options.map((o, i) => (
              <li key={i} className={i === q.correct_index ? "good" : i === q.selected ? "bad" : ""}>
                <span className="bubble">{LETTERS[i]}</span>
                {o !== LETTERS[i] && <span>{o}</span>}
                {i === q.correct_index && <span className="verdict">✓ Correct answer</span>}
                {i === q.selected && i !== q.correct_index && <span className="verdict">✗ Your answer</span>}
              </li>
            ))}
          </ul>
          {!q.correct && <p className="miss"><strong>{describeMiss(q)}</strong></p>}
          {q.explanation && (q.correct ? (
            <details><summary>See how to solve it</summary><p className="explain">{q.explanation}</p></details>
          ) : (
            <p className="explain"><strong>How to solve it:</strong> {q.explanation}</p>
          ))}
        </div>
      ))}
    </div>
  );
}
