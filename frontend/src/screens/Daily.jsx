import { useEffect, useState } from "react";
import { api } from "../api";
import { scaledMinutes, settingFor, validateSetting } from "../daily-logic";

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
      <div className="card stack">
        <h3>Daily papers</h3>
        <p className="muted">
          Switch a section on for a learner and the generator script makes a fresh paper each day. Run <code>python generator/daily.py</code> on
          your computer (or put it on a schedule, see generator/README.md). New papers appear on the learner's home screen and in your Inbox.
        </p>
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
