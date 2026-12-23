import { useEffect, useState } from "react";
import { api, clearToken, getToken } from "./api";
import Admin from "./screens/Admin";
import Exam from "./screens/Exam";
import Home from "./screens/Home";
import Login from "./screens/Login";
import Summary from "./screens/Summary";

export default function App() {
  const [me, setMe] = useState(undefined); // undefined = checking, null = signed out
  const [view, setView] = useState({ name: "home" });

  useEffect(() => {
    if (!getToken()) return setMe(null);
    api("/api/me").then(setMe).catch(() => setMe(null));
  }, []);

  useEffect(() => {
    const ended = () => setMe(null);
    window.addEventListener("session-ended", ended);
    return () => window.removeEventListener("session-ended", ended);
  }, []);

  const signOut = () => { clearToken(); setView({ name: "home" }); setMe(null); };
  const go = (name, extra = {}) => setView({ name, ...extra });

  if (me === undefined) return <p className="center">Loading…</p>;
  if (me === null) return <Login onSignedIn={setMe} />;

  let body;
  if (me.role === "admin") {
    body = <Admin />;
  } else if (view.name === "exam") {
    body = <Exam attemptId={view.attemptId} onDone={(id) => go("summary", { attemptId: id })}
                 onExit={() => go("home")} />;
  } else if (view.name === "summary") {
    body = <Summary attemptId={view.attemptId} onBack={() => go("home")} />;
  } else {
    body = <Home onOpen={(attemptId) => go("exam", { attemptId })}
                 onResult={(attemptId) => go("summary", { attemptId })} />;
  }

  return (
    <>
      <header className="bar">
        <strong>Selective Practice</strong>
        <span>{me.name || me.username} ({me.role}) <button className="link" onClick={signOut}>Sign out</button></span>
      </header>
      <main>{body}</main>
    </>
  );
}
