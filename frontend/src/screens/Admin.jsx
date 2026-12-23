import { useEffect, useState } from "react";
import { api } from "../api";
import Summary from "./Summary";

const SAMPLE = `{
  "title": "Maths practice 1",
  "exam": "selective",
  "section": "maths",
  "minutes": 15,
  "questions": [
    {
      "stem": "What is 7 x 8?",
      "options": ["54", "56", "58", "64"],
      "answer": "B",
      "explanation": "7 x 8 = 56 because 7 x 4 = 28 and 28 + 28 = 56.",
      "topic": "number"
    }
  ]
}`;

export default function Admin() {
  const [tab, setTab] = useState("papers");
  const [profiles, setProfiles] = useState([]);
  const [papers, setPapers] = useState([]);
  const [attempts, setAttempts] = useState([]);
  const [msg, setMsg] = useState("");
  const [viewing, setViewing] = useState(null);

  const loadAll = () => {
    api("/api/admin/profiles").then(setProfiles);
    api("/api/admin/papers").then(setPapers);
    api("/api/admin/attempts").then(setAttempts);
  };
  useEffect(loadAll, []);
  const run = async (fn, ok) => {
    try { await fn(); setMsg(ok || "Done"); loadAll(); } catch (e) { setMsg(`Error: ${e.message}`); }
  };

  if (viewing) return <Summary attemptId={viewing} onBack={() => setViewing(null)} />;
  const learners = profiles.filter((p) => p.role === "learner" && p.active);

  return (
    <div className="stack">
      <div className="tabs">
        {["papers", "learners", "attempts"].map((t) => (
          <button key={t} className={tab === t ? "primary" : ""} onClick={() => { setTab(t); setMsg(""); }}>{t}</button>
        ))}
      </div>
      {msg && <p className={msg.startsWith("Error") ? "error" : "ok"}>{msg}</p>}
      {tab === "learners" && <People profiles={profiles} run={run} />}
      {tab === "papers" && <Papers papers={papers} learners={learners} run={run} />}
      {tab === "attempts" && (
        <div className="card">
          {attempts.length === 0 ? <p>No attempts yet.</p> : (
            <table><thead><tr><th>Learner</th><th>Paper</th><th>Status</th><th>Score</th><th /></tr></thead>
              <tbody>{attempts.map((a) => (
                <tr key={a.id}><td>{a.learner}</td><td>{a.paper}</td><td>{a.status}</td><td>{a.score ?? "-"}</td>
                  <td>{a.status !== "in_progress" && <button onClick={() => setViewing(a.id)}>View</button>}</td></tr>
              ))}</tbody></table>
          )}
        </div>
      )}
    </div>
  );
}

function People({ profiles, run }) {
  const [username, setUsername] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("learner");
  const resetPassword = (p) => {
    const pw = window.prompt(`New password for ${p.username} (at least 6 characters)`);
    if (pw) run(() => api(`/api/admin/profiles/${p.id}`, { method: "PATCH", body: { password: pw } }), "Password changed");
  };
  return (
    <div className="card stack">
      <table><thead><tr><th>Name</th><th>Username</th><th>Role</th><th /></tr></thead>
        <tbody>{profiles.map((p) => (
          <tr key={p.id}><td>{p.name}</td><td>{p.username}</td><td>{p.role}</td>
            <td className="row">
              <button onClick={() => run(() => api(`/api/admin/profiles/${p.id}`, { method: "PATCH", body: { active: !p.active } }))}>
                {p.active ? "Deactivate" : "Activate"}</button>
              <button onClick={() => resetPassword(p)}>Reset password</button>
            </td></tr>
        ))}</tbody></table>
      <h3>Add a person</h3>
      <div className="row">
        <input placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} />
        <input placeholder="Username (3-32 letters/numbers)" autoCapitalize="none" value={username} onChange={(e) => setUsername(e.target.value)} />
        <input placeholder="Password (6+ characters)" type="text" value={password} onChange={(e) => setPassword(e.target.value)} />
        <select value={role} onChange={(e) => setRole(e.target.value)}><option value="learner">learner</option><option value="admin">admin</option></select>
        <button className="primary" disabled={!username || password.length < 6}
          onClick={() => run(() => api("/api/admin/profiles", { method: "POST", body: { username, name, role, password } }), "Added").then(() => { setUsername(""); setName(""); setPassword(""); })}>Add</button>
      </div>
    </div>
  );
}

function Papers({ papers, learners, run }) {
  const [text, setText] = useState("");
  const [pick, setPick] = useState({}); // paperId -> Set of learner ids

  const importPaper = () => {
    let data;
    try { data = JSON.parse(text); } catch { return run(async () => { throw new Error("That is not valid JSON"); }); }
    return run(() => api("/api/admin/papers/import", { method: "POST", body: data }), "Paper imported").then(() => setText(""));
  };
  const toggle = (pid, lid) => setPick((p) => {
    const s = new Set(p[pid] || []);
    s.has(lid) ? s.delete(lid) : s.add(lid);
    return { ...p, [pid]: s };
  });

  return (
    <div className="stack">
      <div className="card stack">
        <h3>Import a paper (JSON)</h3>
        <input type="file" accept="application/json,.json" onChange={async (e) => { const f = e.target.files[0]; if (f) setText(await f.text()); }} />
        <textarea rows={10} placeholder={SAMPLE} value={text} onChange={(e) => setText(e.target.value)} />
        <div className="row"><button className="link" onClick={() => setText(SAMPLE)}>Fill with an example</button>
          <button className="primary" disabled={!text.trim()} onClick={importPaper}>Import</button></div>
      </div>
      {papers.map((p) => (
        <div className="card stack" key={p.id}>
          <div className="row"><div><strong>{p.title}</strong>
            <div className="muted">{p.section} · {p.question_count} questions · {p.minutes} min · {p.status}</div></div>
            <button onClick={() => run(() => api(`/api/admin/papers/${p.id}`, { method: "PATCH", body: { status: p.status === "pulled" ? "published" : "pulled" } }))}>
              {p.status === "pulled" ? "Restore" : "Pull"}</button></div>
          <div className="row">Assign to:
            {learners.map((l) => (
              <label key={l.id}><input type="checkbox" checked={(pick[p.id] || new Set(p.assigned_to)).has(l.id)}
                onChange={() => toggle(p.id, l.id)} /> {l.name || l.username}{p.assigned_to.includes(l.id) ? " (assigned)" : ""}</label>
            ))}
            <button disabled={!(pick[p.id] && pick[p.id].size)} onClick={() => run(() => api(`/api/admin/papers/${p.id}/assign`, { method: "POST", body: { learner_ids: [...pick[p.id]] } }), "Assigned")}>Assign</button>
          </div>
        </div>
      ))}
    </div>
  );
}
