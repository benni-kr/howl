import React from "react";
import ReactDOM from "react-dom/client";
import { store } from "./state/store";
import { Provider } from "react-redux";
import App from "./App";

import { cleanLink, signIn } from "./api/session";

localStorage.removeItem("howl_auth_token");
localStorage.removeItem("howl_alias");
const url = new URL(window.location.href);
const guest = cleanLink(url);
if (url.href !== window.location.href) window.history.replaceState(window.history.state, "", url);
function render() {
  ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <Provider store={store}>
        <App />
      </Provider>
    </React.StrictMode>,
  );
}
if (guest) {
  document.getElementById("root")!.textContent = "Starting your guest session…";
  void signIn("guest").then(render, render);
} else render();
