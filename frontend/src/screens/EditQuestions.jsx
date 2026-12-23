import { useEffect, useState } from "react";
import { api } from "../api";
import { LETTERS, buildApproval, changes, fromSaved, problems } from "../review-logic";
import PageViewer from "./PageViewer";

// Fix wording, options, the correct answer or the explanation of a paper that is already live.
export default function EditQuestions({ paperId, onClose }) {
  const [data, setData] = useState(null);
  const [original, setOriginal] = useState([]);
  const [items, setItems] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api(`/api/admin/papers/${paperId}/questions`)
      .then((d) => { setData(d); const list = d.items.map(fromSaved); setOriginal(list); setItems(list); })
      .catch((e) => setError(e.message));
  }, [paperId]);

  const set = (i, patch) => setItems((all) => all.map((q, k) => (k === i ? { ...q, ...patch } : q)));
  const setOption = (i, j, v) => set(i, { options: items[i].options.map((o, k) => (k === j ? v : o)) });

  if (!data) {
    return error
      ? <div className="card stack"><p className="error">{error}</p><div><button onClick={() => onClose("")}>Back</button></div></div>
      : <p className="center">Loading…</p>;
  }

  const fix = problems(items);
  const edits = changes(original, items);
  const save = async () => {
    setBusy(true);
    setError("");
    try {
      const r = await api(`/api/admin/papers/${paperId}/questions`, { method: "PUT", body: buildApproval(items) });
      const parts = [`Saved ${edits.length} changed question${edits.length === 1 ? "" : "s"}.`];
      if (r.scores_updated) parts.push(`${r.scores_updated} finished attempt${r.scores_updated === 1 ? " was" : "s were"} re-marked.`);
      onClose(parts.join(" "));
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  };

  return (
    <div className="stack">
      <div className="card row">
        <div>
          <strong>Edit questions: {data.title}</strong>
          <div className="muted">Changes apply straight away. If you change a correct answer, finished attempts are re-marked.</div>
        </div>
        <button onClick={() => onClose("")}>Back</button>
      </div>
      <div className={data.page_count > 0 ? "split" : ""}>
        {data.page_count > 0 && <PageViewer paperId={paperId} count={data.page_count} />}
        <div className="stack">
          {items.map((q, i) => {
            const changed = edits.find((e) => e.position === q.position);
            return (
              <div className="card stack" key={q.position} id={`edit-${q.position}`}>
                <strong>Question {q.position}{changed && <span className="warn"> · changed: {changed.what.join(", ")}</span>}</strong>
                <textarea rows={3} value={q.stem} aria-label={`Question ${q.position} text`} onChange={(e) => set(i, { stem: e.target.value })} />
                {q.options.map((o, j) => (
                  <label key={j} className="row" style={{ justifyContent: "flex-start" }}>
                    <input type="radio" name={`ans-${i}`} checked={q.answer === j} onChange={() => set(i, { answer: j })} aria-label={`Correct answer is ${LETTERS[j]}`} />
                    <strong>{LETTERS[j]}</strong>
                    <input style={{ flex: 1 }} value={o} onChange={(e) => setOption(i, j, e.target.value)} />
                  </label>
                ))}
                <textarea rows={3} value={q.explanation} aria-label={`Question ${q.position} explanation`} onChange={(e) => set(i, { explanation: e.target.value })} />
                <div className="row" style={{ justifyContent: "flex-start" }}>
                  <input placeholder="Topic" value={q.topic} onChange={(e) => set(i, { topic: e.target.value })} />
                  <label>Difficulty <select value={q.difficulty} onChange={(e) => set(i, { difficulty: Number(e.target.value) })}>{[1, 2, 3, 4, 5].map((d) => <option key={d}>{d}</option>)}</select></label>
                  {data.page_count > 0 && (
                    <label>Show page with question <select value={q.figure_page || ""} onChange={(e) => set(i, { figure_page: e.target.value ? Number(e.target.value) : null })}>
                      <option value="">none</option>
                      {Array.from({ length: data.page_count }, (_, p) => <option key={p + 1} value={p + 1}>page {p + 1}</option>)}
                    </select></label>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
      <div className="card stack">
        {fix.length > 0 && <ul className="error">{fix.slice(0, 6).map((p) => <li key={p}>{p}</li>)}{fix.length > 6 && <li>…and {fix.length - 6} more</li>}</ul>}
        {error && <p className="error">{error}</p>}
        <div className="row" style={{ justifyContent: "flex-start" }}>
          <button className="primary" disabled={busy || fix.length > 0 || edits.length === 0} onClick={save}>
            {busy ? "Saving…" : edits.length ? `Save ${edits.length} changed question${edits.length === 1 ? "" : "s"}` : "No changes yet"}
          </button>
          <button onClick={() => onClose("")}>Cancel</button>
        </div>
      </div>
    </div>
  );
}
