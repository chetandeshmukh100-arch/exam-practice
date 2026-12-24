import { useEffect, useState } from "react";
import { api, clearToken, getToken } from "./api";
import Admin from "./screens/Admin";
import Exam from "./screens/Exam";
import Home from "./screens/Home";
import Login from "./screens/Login";
import Summary from "./screens/Summary";
import { Logo } from "./ui";

export default function App() {
  const [me, setMe] = useState(undefined); // undefined = checking, null = signed out
  const [view, setView] = useState({ name: "home" });
  const [timedOut, setTimedOut] = useState(false);

  useEffect(() => {
    if (!getToken()) return setMe(null);
    api("/api/me").then(setMe).catch(() => setMe(null));
  }, []);

  useEffect(() => {
    const ended = () => { setTimedOut(true); setMe(null); };
    window.addEventListener("session-ended", ended);
    return () => window.removeEventListener("session-ended", ended);
  }, []);

  const signOut = () => { clearToken(); setTimedOut(false); setView({ name: "home" }); setMe(null); };
  const go = (name, extra = {}) => setView({ name, ...extra });

  if (me === undefined) return <p className="center">Loading…</p>;
  if (me === null) return <Login notice={timedOut ? "Your session timed out. Please sign in again." : ""}
                              onSignedIn={(u) => { setTimedOut(false); setMe(u); }} />;

  let body;
  if (me.role === "admin") {
    body = <Admin />;
  } else if (view.name === "exam") {
    body = <Exam attemptId={view.attemptId} onDone={(id) => go("summary", { attemptId: id })}
                 onExit={() => go("home")} />;
  } else if (view.name === "summary") {
    body = <Summary attemptId={view.attemptId} onBack={() => go("home")} />;
  } else {
    body = <Home name={me.name || me.username} onOpen={(attemptId) => go("exam", { attemptId })}
                 onResult={(attemptId) => go("summary", { attemptId })} />;
  }

  return (
    <>
      <header className="bar">
        <Logo />
        <span className="who">
          <span className="avatar" aria-hidden="true">{(me.name || me.username)[0].toUpperCase()}</span>
          <span className="name">{me.name || me.username}{me.role === "admin" && <span className="muted"> (admin)</span>}</span>
          <button onClick={signOut}>Sign out</button>
        </span>
      </header>
      <main>{body}</main>
    </>
  );
}
