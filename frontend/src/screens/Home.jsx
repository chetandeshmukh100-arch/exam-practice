import { useEffect, useState } from "react";
import { api } from "../api";

export default function Home({ onOpen, onResult }) {
  const [papers, setPapers] = useState(null);
  const [error, setError] = useState("");

  const load = () => api("/api/papers").then(setPapers).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function begin(p) {
    try {
      const { attempt_id } = await api(`/api/papers/${p.id}/start`, { method: "POST" });
      onOpen(attempt_id);
    } catch (e) { setError(e.message); }
  }

  if (error) return <p className="error">{error}</p>;
  if (!papers) return <p className="center">Loading…</p>;
  if (papers.length === 0) return <p className="center">No papers yet. Check back later.</p>;

  return (
    <div className="stack">
      <h2>Your papers</h2>
      {papers.map((p) => (
        <div className="card row" key={p.id}>
          <div>
            <strong>{p.title}</strong>
            <div className="muted">{p.section} · {p.question_count} questions · {p.minutes} min</div>
          </div>
          {p.attempt_status === "in_progress" && <button className="primary" onClick={() => onOpen(p.attempt_id)}>Continue</button>}
          {p.attempt_status === null && <button className="primary" onClick={() => begin(p)}>Start</button>}
          {(p.attempt_status === "submitted" || p.attempt_status === "expired") && (
            <button onClick={() => onResult(p.attempt_id)}>Results ({p.score}/{p.question_count})</button>
          )}
        </div>
      ))}
    </div>
  );
}
