import { useState } from "react";
import { login } from "../api";
import { Logo } from "../ui";

export default function Login({ onSignedIn, notice }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [shown, setShown] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      onSignedIn(await login(username, password));
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <div className="signin">
      <form className="card stack" onSubmit={submit}>
        <Logo />
        <h1>Sign in to start practising</h1>
        {notice && !error && <p className="notice">{notice}</p>}
        {error && <p className="notice" role="alert">{error}</p>}
        <label className="field">Username
          <input autoComplete="username" autoCapitalize="none" autoFocus value={username}
                 onChange={(e) => setUsername(e.target.value)} required />
        </label>
        <div className="field">
          <label htmlFor="password">Password</label>
          <div className="password">
            <input id="password" type={shown ? "text" : "password"} autoComplete="current-password" value={password}
                   onChange={(e) => setPassword(e.target.value)} required />
            <button type="button" aria-pressed={shown} onClick={() => setShown(!shown)}>{shown ? "Hide" : "Show"}</button>
          </div>
        </div>
        <button className="primary" disabled={busy || !username || !password}>{busy ? "Signing in…" : "Sign in"}</button>
        <p className="muted center-text">Forgot your password? Ask a parent to reset it.</p>
      </form>
    </div>
  );
}
