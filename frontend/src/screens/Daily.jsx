import { useEffect, useState } from "react";
import { api } from "../api";
import { anyActive, generateProblem, requestStatus, scaledMinutes, settingFor, validateSetting } from "../daily-logic";

// Who gets a generated paper each day, for which section, how long.
export default function Daily() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const load = () => api("/api/admin/daily").then(setData).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  if (error && !data) return <p className="error">{error}</p>;
  if (!data) return <p className="center">Loading…</p>;
  if (data.learners.length === 0) return <div className="card"><p>Add a learner first (Learners tab).</p></div>;

  return (
    <div className="stack">
      <GenerateNow data={data} onError={setError} />
      <div className="card stack">
        <h3>Every day, automatically</h3>
        <p className="muted">Switch a section on for a learner and a fresh paper is made for them each day, whenever the generator runs
          (<code>python generator/daily.py</code>, or on a schedule: see generator/README.md).</p>
        {error && <p className="error">{error}</p>}
      </div>
      {data.learners.map((l) => (
        <div className="card stack" key={l.id}>
          <strong>{l.name}</strong>
          {data.exams.flatMap((e) => e.sections.map((s) => (
            <Row key={`${e.id}-${s.id}`} learner={l} exam={e} section={s} saved={settingFor(data.settings, l.id, e.id, s)}
                 onSaved={load} onError={setError} />
          )))}
        </div>
      ))}
    </div>
  );
}

function Row({ learner, exam, section, saved, onSaved, onError }) {
  const [questions, setQuestions] = useState(saved.questions ?? section.daily_questions);
  const [minutes, setMinutes] = useState(saved.minutes ?? section.minutes);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setQuestions(saved.questions ?? section.daily_questions);
    setMinutes(saved.minutes ?? section.minutes);
  }, [saved.questions, saved.minutes, section.daily_questions, section.minutes]);

  const problem = validateSetting({ questions, minutes });
  const save = async (enabled) => {
    setBusy(true);
    onError("");
    try {
      await api("/api/admin/daily", { method: "PUT", body: { learner_id: learner.id, exam: exam.id, section: section.id, enabled, questions: Number(questions), minutes: Number(minutes) } });
      await onSaved();
    } catch (e) { onError(e.message); }
    setBusy(false);
  };
  // Changing the question count suggests proportional time, which the admin can still edit.
  const changeQuestions = (v) => {
    setQuestions(v);
    const n = Number(v);
    if (Number.isInteger(n) && n >= 1 && n <= 100) setMinutes(scaledMinutes(section.minutes, section.daily_questions, n));
  };

  return (
    <div className="row" style={{ justifyContent: "flex-start", flexWrap: "wrap" }}>
      <label style={{ minWidth: 220 }}>
        <input type="checkbox" checked={saved.enabled} disabled={busy || !!problem} onChange={(e) => save(e.target.checked)} />
        {" "}{exam.name.replace("NSW ", "")}: {section.name}
      </label>
      <label>Questions <input type="number" min="1" max="100" value={questions} style={{ width: 70 }} onChange={(e) => changeQuestions(e.target.value)} /></label>
      <label>Minutes <input type="number" min="1" max="180" value={minutes} style={{ width: 70 }} onChange={(e) => setMinutes(e.target.value)} /></label>
      <span className="muted">{section.options} options each</span>
      <button disabled={busy || !!problem} onClick={() => save(saved.enabled)}>Save</button>
      {problem && <span className="error">{problem}</span>}
    </div>
  );
}

// Make a paper right now for the learners you tick. Each gets their own fresh paper.
function GenerateNow({ data, onError }) {
  const options = data.exams.flatMap((e) => e.sections.map((s) => ({ key: `${e.id}|${s.id}`, exam: e, section: s })));
  const [pick, setPick] = useState(options[0]?.key);
  const chosen = options.find((o) => o.key === pick) || options[0];
  const [questions, setQuestions] = useState(chosen.section.daily_questions);
  const [minutes, setMinutes] = useState(chosen.section.minutes);
  const [learnerIds, setLearnerIds] = useState([]);
  const [requests, setRequests] = useState([]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = () => api("/api/admin/generate").then((d) => { setRequests(d.requests); return d; }).catch(() => null);
  useEffect(() => { refresh(); }, []);
  useEffect(() => {  // while a paper is being made, look again every few seconds
    if (!anyActive(requests)) return undefined;
    const t = setInterval(refresh, 4000);
    return () => clearInterval(t);
  }, [requests]);

  const changeSection = (key) => {
    setPick(key);
    const o = options.find((x) => x.key === key);
    setQuestions(o.section.daily_questions);
    setMinutes(o.section.minutes);
  };
  const changeQuestions = (v) => {
    setQuestions(v);
    const n = Number(v);
    if (Number.isInteger(n) && n >= 1 && n <= 100) setMinutes(scaledMinutes(chosen.section.minutes, chosen.section.daily_questions, n));
  };
  const toggle = (id) => setLearnerIds((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]));

  const problem = generateProblem({ learnerIds, questions, minutes });
  const go = async () => {
    setBusy(true);
    setNote("");
    onError("");
    try {
      const r = await api("/api/admin/generate", { method: "POST", body: { learner_ids: learnerIds, exam: chosen.exam.id, section: chosen.section.id, questions: Number(questions), minutes: Number(minutes) } });
      setLearnerIds([]);
      setNote(r.generator.startsWith("off:")
        ? `Queued. The generator was not started automatically (${r.generator.slice(4)}). Run python generator/daily.py on your computer.`
        : "Started. This takes a few minutes; the status below updates by itself.");
      await refresh();
    } catch (e) { onError(e.message); }
    setBusy(false);
  };
  const nameOf = (id) => data.learners.find((l) => l.id === id)?.name || "";

  return (
    <div className="card stack">
      <h3>Generate a paper now</h3>
      <div className="row" style={{ justifyContent: "flex-start", flexWrap: "wrap" }}>
        <label>Section <select value={pick} onChange={(e) => changeSection(e.target.value)}>
          {options.map((o) => <option key={o.key} value={o.key}>{o.exam.name.replace("NSW ", "")}: {o.section.name}</option>)}</select></label>
        <label>Questions <input type="number" min="1" max="100" value={questions} style={{ width: 70 }} onChange={(e) => changeQuestions(e.target.value)} /></label>
        <label>Minutes <input type="number" min="1" max="180" value={minutes} style={{ width: 70 }} onChange={(e) => setMinutes(e.target.value)} /></label>
        <span className="muted">{chosen.section.options} options each</span>
      </div>
      <div className="row" style={{ justifyContent: "flex-start", flexWrap: "wrap" }}>
        <strong>Assign to:</strong>
        {data.learners.map((l) => (
          <label key={l.id}><input type="checkbox" checked={learnerIds.includes(l.id)} onChange={() => toggle(l.id)} /> {l.name}</label>
        ))}
      </div>
      <div className="row" style={{ justifyContent: "flex-start" }}>
        <button className="primary" disabled={busy || !!problem} onClick={go}>
          {busy ? "Starting…" : learnerIds.length > 1 ? `Generate ${learnerIds.length} papers` : "Generate paper"}</button>
        {problem && <span className="muted">{problem}</span>}
      </div>
      {note && <p className="ok">{note}</p>}
      {requests.length > 0 && (
        <table><thead><tr><th>For</th><th>Paper</th><th>Status</th></tr></thead>
          <tbody>{requests.map((r) => { const s = requestStatus(r); return (
            <tr key={r.id}><td>{r.learner || nameOf(r.learner_id)}</td>
              <td>{r.questions} questions, {r.minutes} min</td>
              <td className={s.tone === "muted" ? "muted" : s.tone}>{s.text}</td></tr>); })}</tbody></table>
      )}
    </div>
  );
}
