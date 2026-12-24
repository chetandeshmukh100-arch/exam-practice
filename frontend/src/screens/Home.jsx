import { useEffect, useState } from "react";
import { api } from "../api";
import { averagePercent, groupPapers, percent, subject } from "../home-logic";

export default function Home({ name, onOpen, onResult }) {
  const [papers, setPapers] = useState(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState("todo");
  const [starting, setStarting] = useState(null); // paper waiting for "yes, start the clock"
  const [busy, setBusy] = useState(false);

  useEffect(() => { api("/api/papers").then(setPapers).catch((e) => setError(e.message)); }, []);

  async function begin(p) {
    setBusy(true);
    setError("");
    try {
      const { attempt_id } = await api(`/api/papers/${p.id}/start`, { method: "POST" });
      onOpen(attempt_id);
    } catch (e) { setError(e.message); setBusy(false); }
  }

  if (!papers) return error ? <p className="notice" role="alert">{error}</p> : <p className="center">Loading…</p>;

  const { todo, done } = groupPapers(papers);
  const list = tab === "todo" ? todo : done;
  const average = averagePercent(done);

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>Hi {name}</h1>
          <p>{todo.length ? `You have ${todo.length} paper${todo.length === 1 ? "" : "s"} to do.` : "You are all caught up."}</p>
        </div>
        <dl className="stats">
          <div><dt>To do</dt><dd>{todo.length}</dd></div>
          <div><dt>Finished</dt><dd>{done.length}</dd></div>
          <div><dt>Average score</dt><dd>{average === null ? "–" : `${average}%`}</dd></div>
        </dl>
      </section>
      {error && <p className="notice" role="alert">{error}</p>}
      <div>
        <div className="segmented" role="group" aria-label="Which papers to show">
          <button aria-pressed={tab === "todo"} onClick={() => setTab("todo")}>To do ({todo.length})</button>
          <button aria-pressed={tab === "done"} onClick={() => setTab("done")}>Finished ({done.length})</button>
        </div>
      </div>
      {list.length === 0 && (
        <div className="card empty">
          {tab === "todo" ? "No papers to do right now. Check back later." : "Your results will show here after you finish a paper."}
        </div>
      )}
      <div className="papers">
        {list.map((p) => {
          const s = subject(p.section);
          const running = p.attempt_status === "in_progress";
          return (
            <article className={`card paper s-${s.id}`} key={p.id}>
              <div className="paper-top">{s.name}{running && <span className="chip">Clock running</span>}</div>
              <div className="paper-body">
                <h3>{p.title}</h3>
                <div className="muted">{p.question_count} questions, {p.minutes} minutes</div>
                {tab === "done" ? (
                  <>
                    <div className="scoreline">
                      <strong>{p.score} of {p.question_count}</strong>
                      <span className="chip">{percent(p.score, p.question_count)}%</span>
                    </div>
                    <button onClick={() => onResult(p.attempt_id)}>See results</button>
                  </>
                ) : running ? (
                  <button className="primary" onClick={() => onOpen(p.attempt_id)}>Continue</button>
                ) : starting === p.id ? (
                  <div className="confirm">
                    The {p.minutes}-minute timer starts now and cannot be paused.
                    <div className="row">
                      <button onClick={() => setStarting(null)}>Not yet</button>
                      <button className="primary" style={{ width: "auto" }} disabled={busy} onClick={() => begin(p)}>Start the timer</button>
                    </div>
                  </div>
                ) : (
                  <button className="primary" onClick={() => setStarting(p.id)}>Start</button>
                )}
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
