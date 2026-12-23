import { useEffect, useState } from "react";
import { api } from "../api";
import { LETTERS, buildApproval, flags, problems, toEditable } from "../review-logic";
import PageViewer from "./PageViewer";

export default function Review({ paperId, onClose }) {
  const [data, setData] = useState(null);
  const [items, setItems] = useState([]);
  const [error, setError] = useState("");
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api(`/api/admin/papers/${paperId}/extraction`)
      .then((d) => { setData(d); setItems(d.items.map(toEditable)); })
      .catch((e) => setError(e.message));
  }, [paperId]);

  const set = (i, patch) => setItems((all) => all.map((q, k) => (k === i ? { ...q, ...patch } : q)));
  const setOption = (i, j, v) => set(i, { options: items[i].options.map((o, k) => (k === j ? v : o)) });

  if (error) return <div className="card"><p className="error">{error}</p><button onClick={onClose}>Back</button></div>;
  if (!data) return <p className="center">Loading…</p>;

  if (data.status !== "needs_review") {
    return (
      <div className="card stack">
        <strong>{data.status === "failed" ? "The generator could not read this paper" : `Nothing to review yet (status: ${data.status})`}</strong>
        {data.error && <p className="error">{data.error}</p>}
        <div><button onClick={() => onClose(false)}>Back</button></div>
      </div>
    );
  }

  const fix = problems(items);
  const approve = async () => {
    setBusy(true);
    setError("");
    try {
      await api(`/api/admin/papers/${paperId}/extraction/approve`, { method: "POST", body: buildApproval(items) });
      onClose(true);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  };

  return (
    <div className="stack">
      <div className="card row">
        <div>
          <strong>Review what the AI read</strong>
          <div className="muted">Check each question against the pages. {data.has_key ? "Your typed answer key is used unless you change it here." : "You gave no answer key, so the AI's answers are used. Check each one."}</div>
          {data.extra_numbers.length > 0 && <div className="warn">The AI also found question numbers {data.extra_numbers.join(", ")}, which are not in this paper. They were ignored.</div>}
        </div>
        <button onClick={() => onClose(false)}>Back</button>
      </div>
      <div className="split">
        <PageViewer paperId={paperId} count={data.page_count} />
        <div className="stack">
          {items.map((q, i) => (
            <div className="card stack" key={q.position}>
              <strong>Question {q.position}</strong>
              {flags(q).map((f) => <div className="warn" key={f}>{f}</div>)}
              <textarea rows={3} value={q.stem} placeholder="Question text" onChange={(e) => set(i, { stem: e.target.value })} />
              {q.options.map((o, j) => (
                <label key={j} className="row" style={{ justifyContent: "flex-start" }}>
                  <input type="radio" name={`ans-${i}`} checked={q.answer === j} onChange={() => set(i, { answer: j })} aria-label={`Correct answer is ${LETTERS[j]}`} />
                  <strong>{LETTERS[j]}</strong>
                  <input style={{ flex: 1 }} value={o} onChange={(e) => setOption(i, j, e.target.value)} />
                </label>
              ))}
              <textarea rows={3} value={q.explanation} placeholder="Step-by-step explanation for the child" onChange={(e) => set(i, { explanation: e.target.value })} />
              <div className="row" style={{ justifyContent: "flex-start" }}>
                <input placeholder="Topic" value={q.topic} onChange={(e) => set(i, { topic: e.target.value })} />
                <label>Difficulty <select value={q.difficulty} onChange={(e) => set(i, { difficulty: e.target.value })}>{[1, 2, 3, 4, 5].map((d) => <option key={d}>{d}</option>)}</select></label>
                <label>Show page with question <select value={q.figure_page || ""} onChange={(e) => set(i, { figure_page: e.target.value ? Number(e.target.value) : null })}>
                  <option value="">none</option>
                  {Array.from({ length: data.page_count }, (_, p) => <option key={p + 1} value={p + 1}>page {p + 1}</option>)}
                </select></label>
              </div>
            </div>
          ))}
        </div>
      </div>
      <div className="card stack">
        {fix.length > 0 && <ul className="error">{fix.slice(0, 6).map((p) => <li key={p}>{p}</li>)}{fix.length > 6 && <li>…and {fix.length - 6} more</li>}</ul>}
        <label><input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} /> I have checked every question and answer against the pages</label>
        {error && <p className="error">{error}</p>}
        <div><button className="primary" disabled={busy || fix.length > 0 || !checked} onClick={approve}>{busy ? "Saving…" : "Approve and publish as text questions"}</button></div>
        <p className="muted">After approval the child sees each question as text, one at a time. Pages are only shown for questions where you picked a page.</p>
      </div>
    </div>
  );
}
