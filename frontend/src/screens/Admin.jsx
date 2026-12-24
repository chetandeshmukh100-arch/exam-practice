import { useEffect, useState } from "react";
import { api } from "../api";
import Daily from "./Daily";
import EditQuestions from "./EditQuestions";
import { subject } from "../home-logic";
import Inbox from "./Inbox";
import Review from "./Review";
import Summary from "./Summary";
import { cleanKey, validateUpload } from "../upload-logic";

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
  const [reviewing, setReviewing] = useState(null);
  const [editing, setEditing] = useState(null);
  const [inbox, setInbox] = useState(null);
  const [inboxError, setInboxError] = useState("");

  const loadAll = () => {
    api("/api/admin/profiles").then(setProfiles);
    api("/api/admin/papers").then(setPapers);
    api("/api/admin/attempts").then(setAttempts);
    api("/api/admin/inbox").then((d) => { setInbox(d); setInboxError(""); }).catch((e) => setInboxError(e.message));
  };
  useEffect(loadAll, []);
  const run = async (fn, ok) => {
    try { await fn(); setMsg(ok || "Done"); loadAll(); } catch (e) { setMsg(`Error: ${e.message}`); }
  };

  if (reviewing) return <Review paperId={reviewing} onClose={(done) => { setReviewing(null); if (done) setMsg("Approved. Learners now see these as text questions."); loadAll(); }} />;
  if (editing) return <EditQuestions paperId={editing} onClose={(note) => { setEditing(null); if (note) setMsg(note); loadAll(); }} />;
  if (viewing) return <Summary attemptId={viewing} onBack={() => setViewing(null)} />;
  const learners = profiles.filter((p) => p.role === "learner" && p.active);

  return (
    <div className="admin">
      <nav className="sidenav" aria-label="Admin sections">
        {["papers", "daily", "inbox", "learners", "attempts"].map((t) => (
          <button key={t} aria-current={tab === t ? "page" : undefined} onClick={() => { setTab(t); setMsg(""); }}>
            {t}{t === "inbox" && inbox?.unread > 0 && <span className="count">{inbox.unread}</span>}
          </button>
        ))}
      </nav>
      <div className="stack">
        {msg && (
          <div className={`notice row ${msg.startsWith("Error") ? "" : "good"}`} role="status">
            <span>{msg}</span><button className="link" onClick={() => setMsg("")}>Dismiss</button>
          </div>
        )}
        {tab === "daily" && <Daily />}
        {tab === "inbox" && <Inbox inbox={inbox} error={inboxError} run={run} onEdit={setEditing} />}
        {tab === "learners" && <People profiles={profiles} run={run} />}
        {tab === "papers" && <Papers papers={papers} learners={learners} run={run} onReview={setReviewing} onEdit={setEditing} />}
        {tab === "attempts" && (
          <div className="card">
            <h2>Attempts</h2>
            {attempts.length === 0 ? <p>No attempts yet. They appear when a learner starts a paper.</p> : (
              <div className="table-wrap"><table><thead><tr><th>Learner</th><th>Paper</th><th>Status</th><th>Score</th><th /></tr></thead>
                <tbody>{attempts.map((a) => (
                  <tr key={a.id}><td>{a.learner}</td><td>{a.paper}</td>
                    <td><span className={`chip ${a.status === "submitted" ? "good" : a.status === "expired" ? "warnchip" : ""}`}>{a.status.replace("_", " ")}</span></td>
                    <td>{a.score ?? "-"}</td>
                    <td>{a.status !== "in_progress" && <button onClick={() => setViewing(a.id)}>View</button>}</td></tr>
                ))}</tbody></table></div>
            )}
          </div>
        )}
      </div>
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
      <h2>Learners and admins</h2>
      <div className="table-wrap"><table><thead><tr><th>Name</th><th>Username</th><th>Role</th><th /></tr></thead>
        <tbody>{profiles.map((p) => (
          <tr key={p.id}><td>{p.name}</td><td>{p.username}</td><td>{p.role}</td>
            <td><span className="row start">
              <button onClick={() => run(() => api(`/api/admin/profiles/${p.id}`, { method: "PATCH", body: { active: !p.active } }))}>
                {p.active ? "Deactivate" : "Activate"}</button>
              <button onClick={() => resetPassword(p)}>Reset password</button>
            </span></td></tr>
        ))}</tbody></table></div>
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

function Papers({ papers, learners, run, onReview, onEdit }) {
  const [text, setText] = useState("");
  const [pick, setPick] = useState({}); // paperId -> Set of learner ids
  const [adding, setAdding] = useState(null); // null | "upload" | "import"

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
      <div className="row">
        <h2>Papers ({papers.length})</h2>
        <button className={adding ? "" : "primary"} aria-expanded={!!adding} onClick={() => setAdding(adding ? null : "upload")}>{adding ? "Close" : "Add a paper"}</button>
      </div>
      {adding && (
        <div>
          <div className="segmented" role="group" aria-label="How to add the paper">
            <button aria-pressed={adding === "upload"} onClick={() => setAdding("upload")}>Upload a scan</button>
            <button aria-pressed={adding === "import"} onClick={() => setAdding("import")}>Import JSON</button>
          </div>
        </div>
      )}
      {adding === "upload" && <UploadPaper run={run} />}
      {adding === "import" && (
        <div className="card stack">
          <h3>Import a paper (JSON)</h3>
          <input type="file" accept="application/json,.json" onChange={async (e) => { const f = e.target.files[0]; if (f) setText(await f.text()); }} />
          <textarea rows={10} aria-label="Paper as JSON" placeholder={SAMPLE} value={text} onChange={(e) => setText(e.target.value)} />
          <div className="row"><button className="link" onClick={() => setText(SAMPLE)}>Fill with an example</button>
            <button className="primary" disabled={!text.trim()} onClick={importPaper}>Import</button></div>
        </div>
      )}
      {papers.length === 0 && <div className="card empty">No papers yet. Use "Add a paper", or generate one on the Daily tab.</div>}
      {papers.map((p) => (
        <div className="card stack" key={p.id}>
          <div className="row"><div><h3>{p.title}</h3>
            <div className="meta">
              <span className="chip">{subject(p.section).name}</span>
              <span className="chip quiet">{p.question_count} questions, {p.minutes} min</span>
              <span className={`chip ${p.status === "published" ? "good" : "warnchip"}`}>{p.status}</span>
              {p.origin !== "manual" && <span className="chip quiet">AI daily paper, {p.checks?.blind_matches ?? "?"} of {p.question_count} double-checked</span>}
              {p.kind === "pages" && <span className="chip quiet">Scanned, {p.page_count} pages{p.has_key ? "" : ", no answer key"}</span>}
            </div></div>
            <span className="row">{p.kind === "questions" && <button onClick={() => onEdit(p.id)}>Edit questions</button>}
            <button onClick={() => run(() => api(`/api/admin/papers/${p.id}`, { method: "PATCH", body: { status: p.status === "pulled" ? "published" : "pulled" } }))}>
              {p.status === "pulled" ? "Restore" : "Pull"}</button></span></div>
          {p.kind === "pages" && <Extraction paper={p} run={run} onReview={onReview} />}
          <div className="row assign">Assign to:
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

function UploadPaper({ run }) {
  const [title, setTitle] = useState("");
  const [section, setSection] = useState("maths");
  const [minutes, setMinutes] = useState(40);
  const [count, setCount] = useState(35);
  const [key, setKey] = useState("");
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [fileInput, setFileInput] = useState(0); // changing this resets the file picker

  const problems = validateUpload({ files, key, count: Number(count) });
  const typed = cleanKey(key).length;

  const send = async () => {
    const form = new FormData();
    form.append("title", title);
    form.append("section", section);
    form.append("minutes", String(minutes));
    form.append("question_count", String(count));
    form.append("answer_key", cleanKey(key));
    files.forEach((f) => form.append("files", f));
    setBusy(true);
    await run(() => api("/api/admin/papers/upload", { method: "POST", form }), "Paper uploaded. Next click Extract questions with AI, then review and approve.");
    setBusy(false);
  };

  return (
    <div className="card stack">
      <h3>Upload a paper (PDF, JPG or PNG)</h3>
      <p className="muted">The child sees the pages and picks an answer letter for each question. The AI works out the answers; you check them before the paper goes live. Only upload material you are allowed to use, and remove children's names first.</p>
      <div className="row">
        <input placeholder="Title" value={title} onChange={(e) => setTitle(e.target.value)} />
        <input placeholder="Section" value={section} onChange={(e) => setSection(e.target.value)} />
        <label>Minutes <input type="number" min="1" max="180" value={minutes} onChange={(e) => setMinutes(e.target.value)} style={{ width: 80 }} /></label>
        <label>Questions <input type="number" min="1" max="100" value={count} onChange={(e) => setCount(e.target.value)} style={{ width: 80 }} /></label>
      </div>
      <input key={fileInput} type="file" multiple accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
             onChange={(e) => setFiles([...e.target.files])} />
      <textarea rows={3} placeholder="Answer key (optional). Leave blank and the AI finds the answers. If you type one, use letters in order, e.g. BADC..." value={key} onChange={(e) => setKey(e.target.value)} />
      <div className="muted">{typed === 0 ? "No answer key: the AI will find the answers." : `${typed} of ${count || 0} answers typed`}</div>
      {files.length > 0 && problems.length > 0 && <ul className="error">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
      <div><button className="primary" disabled={busy || !title.trim() || problems.length > 0}
        onClick={async () => { await send(); setFiles([]); setKey(""); setFileInput((n) => n + 1); }}>
        {busy ? "Uploading…" : "Upload paper"}</button></div>
    </div>
  );
}

function Extraction({ paper, run, onReview }) {
  const ask = () => run(() => api(`/api/admin/papers/${paper.id}/extract`, { method: "POST" }), "Queued. Now run the generator script on your computer (see generator/README.md).");
  const s = paper.extract_status;
  return (
    <div className="row" style={{ justifyContent: "flex-start" }}>
      {s === "none" && <button onClick={ask}>Extract questions with AI</button>}
      {s === "queued" && <span className="muted">Waiting for the generator. Run <code>python generator/extract.py</code> on your computer.</span>}
      {s === "extracting" && <span className="muted">The generator is reading this paper…</span>}
      {s === "needs_review" && <><button className="primary" onClick={() => onReview(paper.id)}>Review extracted questions</button><button onClick={ask}>Extract again</button></>}
      {s === "failed" && <><span className="error">Extraction failed.</span><button onClick={() => onReview(paper.id)}>See why</button><button onClick={ask}>Try again</button></>}
    </div>
  );
}
