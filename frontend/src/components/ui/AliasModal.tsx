import React, { useState } from "react";
import { rename, signOut, useSession } from "../../api/session";

export default function AliasModal({ onClose }: { onClose: () => void }) {
  const session = useSession();
  const [name, setName] = useState(session?.actor.alias ?? "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (!session) return null;
  const { alias, role } = session.actor;
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await rename(name);
      onClose();
    } catch {
      setError("Could not save this name. Try another name or retry later.");
    } finally {
      setBusy(false);
    }
  };
  async function logout() {
    setBusy(true);
    try {
      await signOut();
    } catch {
      setError("Could not sign out. Check your connection and try again.");
      setBusy(false);
    }
  }
  return (
    <div className="modal-overlay">
      <form className="modal-content" onSubmit={submit} role="dialog" aria-label="Profile">
        <h2>{alias}</h2>
        <p>Session ends {new Date(session.expires_at * 1000).toLocaleString()}.</p>
        {role === "guest" && (
          <p>
            Your standings are temporary. Signing out ends competitive credit. Verified replays stay
            in research.
          </p>
        )}
        {role === "player" && (
          <>
            <label htmlFor="alias">Display name</label>
            <input
              id="alias"
              className="grid-input"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              pattern="[A-Za-z0-9_\-]{2,20}"
              title="2–20 letters, digits, underscores or hyphens"
              maxLength={20}
              autoFocus
            />
            <p>Standings use your current name. Keep signing in with your original username.</p>
          </>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="modal-actions">
          <button className="btn secondary" type="button" disabled={busy} onClick={logout}>
            Sign out
          </button>
          <button className="btn secondary" type="button" onClick={onClose}>
            Close
          </button>
          {role === "player" && (
            <button className="btn primary" disabled={busy} type="submit">
              Save
            </button>
          )}
        </div>
      </form>
    </div>
  );
}
