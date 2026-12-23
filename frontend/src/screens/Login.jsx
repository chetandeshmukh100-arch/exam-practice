import { useState } from "react";
import { login } from "../api";

export default function Login({ onSignedIn }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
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
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card narrow stack" onSubmit={submit}>
      <h1>Selective Practice</h1>
      <input placeholder="Username" autoComplete="username" autoCapitalize="none" value={username}
             onChange={(e) => setUsername(e.target.value)} required />
      <input placeholder="Password" type="password" autoComplete="current-password" value={password}
             onChange={(e) => setPassword(e.target.value)} required />
      {error && <p className="error" role="alert">{error}</p>}
      <button className="primary" disabled={busy || !username || !password}>Sign in</button>
    </form>
  );
}
