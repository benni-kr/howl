import { configureStore } from "@reduxjs/toolkit";
import gameSliceReducer from "./gameSlice";
import submissionReducer from "./submissionSlice";
import settingsSliceReducer from "./settingsSlice";
import userPreferencesSliceReducer from "./userPreferencesSlice";

import { loadPreferences, writePreference } from "./preferencesStorage";

export const store = configureStore({
  reducer: {
    game: gameSliceReducer,
    submission: submissionReducer,
    settings: settingsSliceReducer,
    userPreferences: userPreferencesSliceReducer,
  },
  preloadedState: loadPreferences(),
});

// These small preferences change rarely. Persist them immediately, not on
// game actions or tooltip ownership changes, so refresh cannot lose an update.
let previous = store.getState();
store.subscribe(() => {
  const state = store.getState();
  if (state.settings !== previous.settings) {
    writePreference("howl_settings", JSON.stringify(state.settings));
  }
  if (state.userPreferences.tutorialsSeen !== previous.userPreferences.tutorialsSeen) {
    writePreference(
      "howl_user_prefs",
      JSON.stringify({ tutorialsSeen: state.userPreferences.tutorialsSeen }),
    );
  }
  previous = state;
});

export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;
