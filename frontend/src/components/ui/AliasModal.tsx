import { useState } from "react";
import { signOut, useSession } from "../../api/session";

export default function AliasModal({ onClose }: { onClose: () => void }) {
  const session = useSession();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (!session) return null;
  const { alias, role } = session.actor;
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
      <div className="modal-content" role="dialog" aria-label="Profile">
        <h2>{alias}</h2>
        <p>Session ends {new Date(session.expires_at * 1000).toLocaleString()}.</p>
        {role === "guest" && (
          <p>
            Your standings are temporary. Signing out ends competitive credit. Verified replays stay
            in research.
          </p>
        )}
        {role === "player" && (
          <p>Enter this name again to continue. Switching names leaves these scores here.</p>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="modal-actions">
          <button className="btn secondary" type="button" disabled={busy} onClick={logout}>
            {role === "player" ? "Switch name or sign out" : "Sign out"}
          </button>
          <button className="btn secondary" type="button" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
