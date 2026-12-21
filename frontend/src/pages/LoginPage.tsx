import React, { useState } from "react";
import { useDispatch } from "react-redux";
import { initializeGame } from "../state/gameSlice";
import { WolfLogo } from "../components/ui/WolfLogo";
import { signIn } from "../api/session";

const LoginPage: React.FC = () => {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [register, setRegister] = useState(false);
  const dispatch = useDispatch();

  async function enter(mode: "guest" | "login" | "register") {
    setError("");
    setIsLoading(true);
    try {
      dispatch(initializeGame({ m: 5, n: 5 }));
      await signIn(mode, username, password);
    } catch (error) {
      setError(error instanceof Error ? error.message : "Could not reach HOWL.");
    } finally {
      setIsLoading(false);
    }
  }
  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "safe center",
        minHeight: "100dvh",
        overflowY: "auto",
        height: "100dvh",
        padding: "20px",
        background: "var(--bg-main)",
      }}
    >
      <div
        style={{
          marginBottom: "32px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
        }}
      >
        <div style={{ color: "var(--logo-color)" }}>
          <WolfLogo size={64} />
        </div>
        <h1
          style={{
            fontFamily: '"Permanent Marker", cursive',
            fontSize: "3rem",
            letterSpacing: "0.12rem",
            textTransform: "uppercase",
            color: "var(--logo-color)",
            marginTop: "8px",
          }}
        >
          HOWL
        </h1>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void enter(register ? "register" : "login");
        }}
        style={{
          display: "flex",
          flexDirection: "column",
          gap: "16px",
          background: "var(--bg-card)",
          padding: "32px",
          borderRadius: "16px",
          border: "1px solid var(--border-subtle)",
          width: "100%",
          maxWidth: "320px",
        }}
      >
        <h2
          style={{
            fontSize: "1.2rem",
            margin: "0 0 8px 0",
            textAlign: "center",
            color: "var(--text-main)",
          }}
        >
          {register ? "Create a player account" : "Sign in"}
        </h2>

        {error && (
          <div
            style={{
              color: "var(--rank-0)",
              fontSize: "0.9rem",
              textAlign: "center",
              background: "rgba(239, 68, 68, 0.1)",
              padding: "8px",
              borderRadius: "8px",
            }}
          >
            {error}
          </div>
        )}

        {register && (
          <small>
            Choose a username of 2–20 letters, numbers, underscores or hyphens and a password of at
            least 15 characters. Save it securely. Password recovery is unavailable.
          </small>
        )}
        <input
          type="text"
          placeholder="Username"
          autoComplete="username"
          aria-label="Username"
          pattern="[A-Za-z0-9_\-]{2,20}"
          title="2–20 letters, digits, underscores or hyphens"
          maxLength={20}
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          required
          style={{
            padding: "12px",
            borderRadius: "8px",
            border: "1px solid var(--border-subtle)",
            background: "var(--bg-inset)",
            color: "var(--text-main)",
            fontSize: "1rem",
          }}
        />
        <input
          type="password"
          placeholder="Password"
          aria-label="Password"
          minLength={register ? 15 : 1}
          maxLength={128}
          autoComplete={register ? "new-password" : "current-password"}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          style={{
            padding: "12px",
            borderRadius: "8px",
            border: "1px solid var(--border-subtle)",
            background: "var(--bg-inset)",
            color: "var(--text-main)",
            fontSize: "1rem",
          }}
        />
        <button
          type="submit"
          disabled={isLoading}
          className="btn primary"
          style={{ marginTop: "4px", padding: "12px" }}
        >
          {isLoading ? "Please wait…" : register ? "Create account" : "Sign in"}
        </button>

        <button
          type="button"
          className="btn secondary"
          disabled={isLoading}
          onClick={() => {
            setRegister(!register);
            setError("");
            setPassword("");
          }}
        >
          {register ? "Already registered? Sign in" : "Create player account"}
        </button>
        <div style={{ display: "flex", alignItems: "center", gap: "12px", margin: "4px 0" }}>
          <div style={{ flex: 1, height: "1px", background: "var(--border-subtle)" }} />
          <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>or</span>
          <div style={{ flex: 1, height: "1px", background: "var(--border-subtle)" }} />
        </div>

        <button
          type="button"
          onClick={() => enter("guest")}
          disabled={isLoading}
          className="btn secondary"
          style={{ padding: "12px", fontSize: "0.95rem", fontWeight: 600 }}
        >
          Explore as Guest
        </button>
        <small>
          Guest scores count for up to 8 hours, until sign-out. Verified replays stay in research.
          Refreshing requires a new sign-in.
        </small>
      </form>
    </div>
  );
};

export default LoginPage;
