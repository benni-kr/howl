import React from "react";
import ReactDOM from "react-dom/client";
import { removePreference } from "./state/preferencesStorage";
import { store } from "./state/store";
import { Provider } from "react-redux";
import App from "./App";

import { cleanLink } from "./api/session";

removePreference("howl_auth_token");
removePreference("howl_alias");
const url = new URL(window.location.href);
cleanLink(url);
if (url.href !== window.location.href) window.history.replaceState(window.history.state, "", url);
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Provider store={store}>
      <App />
    </Provider>
  </React.StrictMode>,
);
