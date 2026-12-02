import React, { useState } from "react";
import { api } from "../api.js";
import { Card, ErrorBox } from "../components/ui.jsx";

export default function Login({ onSignedIn }) {
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.login(password);
      onSignedIn();
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  };

  return (
    <div className="login">
      <Card title="Sign in">
        <form onSubmit={submit} className="form">
          <label>Password
            <input type="password" value={password} autoComplete="current-password" autoFocus required
              maxLength={200} onChange={(e) => setPassword(e.target.value)} />
          </label>
          <ErrorBox error={error} />
          <button className="btn" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        </form>
      </Card>
    </div>
  );
}
