import { api } from "../api";
import { whenText } from "../daily-logic";

// Notifications from the daily generator: new papers and failures.
export default function Inbox({ inbox, error, onEdit, run }) {
  if (!inbox && error) return <div className="card"><p className="error">Could not load the inbox: {error}</p><p className="muted">If the backend was started before the latest update, restart it (see backend/README.md).</p></div>;
  if (!inbox) return <p className="center">Loading…</p>;
  const markRead = (ids) => run(async () => { await api("/api/admin/inbox/read", { method: "POST", body: { ids } }); }, "Marked as read");
  return (
    <div className="stack">
      <div className="card row">
        <div><strong>Inbox</strong><div className="muted">{inbox.unread} unread</div></div>
        <button disabled={!inbox.unread} onClick={() => markRead(null)}>Mark all as read</button>
      </div>
      {inbox.items.length === 0 && <div className="card"><p>Nothing yet. Switch on Daily papers and run the generator.</p></div>}
      {inbox.items.map((n) => (
        <div className="card stack" key={n.id} style={n.read ? { opacity: 0.7 } : undefined}>
          <div className="row">
            <strong className={n.kind === "failed" ? "error" : ""}>{n.kind === "failed" ? "Problem: " : ""}{n.title}</strong>
            <span className="muted">{whenText(n.created_at)}</span>
          </div>
          <div style={{ whiteSpace: "pre-wrap" }}>{n.body}</div>
          <div className="row" style={{ justifyContent: "flex-start" }}>
            {n.paper_id && <button onClick={() => onEdit(n.paper_id)}>Check the questions</button>}
            {!n.read && <button onClick={() => markRead([n.id])}>Mark as read</button>}
          </div>
        </div>
      ))}
    </div>
  );
}
