import { useEffect, useState } from "react";
import { api } from "../api";
import { LETTERS, formatClock } from "../exam-logic";
import { describeMiss, missed } from "../summary-logic";
import PageViewer from "./PageViewer";

export default function Summary({ attemptId, onBack }) {
  const [r, setR] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api(`/api/attempts/${attemptId}/result`).then(setR).catch((e) => setError(e.message));
  }, [attemptId]);

  if (error) return <p className="error">{error} <button onClick={onBack}>Back</button></p>;
  if (!r) return <p className="center">Loading…</p>;

  const toLearn = missed(r.questions);
  return (
    <div className="stack">
      <div className="card">
        <button className="link" onClick={onBack}>← Back</button>
        <h2>{r.paper_title}</h2>
        <p className="score">{r.score} / {r.total}</p>
        <p className="muted">
          Time used {formatClock(r.seconds_used)} of {r.minutes_allowed}:00
          {r.status === "expired" && " (time ran out)"}
        </p>
        {toLearn.length > 0 ? (
          <p>Questions to learn from: {toLearn.map((n, i) => (
            <span key={n}>{i > 0 && ", "}<a href={`#q${n}`}>{n}</a></span>
          ))}. Each one is explained below.</p>
        ) : (
          <p className="ok">Every question was correct. Well done!</p>
        )}
      </div>
      {r.questions.map((q) => (
        <div id={`q${q.position}`} className={`card ${q.correct ? "right" : "wrong"}`} key={q.position}>
          <div className="row">
            <strong>Question {q.position}</strong>
            <span>{q.correct ? "Correct" : q.selected === null ? "Not answered" : "Incorrect"} · {formatClock(q.seconds)}</span>
          </div>
          {q.explanation && <p className="stem">{q.stem}</p>}
          {q.figure_page && <PageViewer paperId={r.paper_id} count={r.page_count} only={[q.figure_page]} />}
          <ul className="plain">
            {q.options.map((o, i) => (
              <li key={i} className={i === q.correct_index ? "good" : i === q.selected ? "bad" : ""}>
                {o === LETTERS[i] ? LETTERS[i] : `${LETTERS[i]}. ${o}`}
                {i === q.correct_index && " ✓ correct answer"}
                {i === q.selected && i !== q.correct_index && " ✗ your answer"}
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
