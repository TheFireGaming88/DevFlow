// Theme and language, applied before the page is painted: this file is loaded in the
// head and only reads localStorage. The server keeps the same two values, so that the
// desktop window and a browser agree; app.js fetches them later (syncPreferences).
"use strict";

window.Prefs = (function () {
  const CHOICES = { theme: ["system", "light", "dark"], language: ["system", "it", "en"] };
  const values = { theme: "system", language: "system" };
  const dark = window.matchMedia("(prefers-color-scheme: dark)");

  function accept(from) {
    let changed = false;
    for (const key of Object.keys(CHOICES)) {
      if (!from || !CHOICES[key].includes(from[key]) || from[key] === values[key]) continue;
      values[key] = from[key];
      changed = true;
    }
    return changed;
  }

  const theme = () => (values.theme === "system" ? (dark.matches ? "dark" : "light") : values.theme);

  function language() {
    if (values.language !== "system") return values.language;
    return (navigator.language || "en").toLowerCase().startsWith("it") ? "it" : "en";
  }

  function apply() {
    document.documentElement.dataset.theme = theme();
    document.documentElement.lang = language();
  }

  function save() {
    try {
      for (const key of Object.keys(CHOICES)) localStorage.setItem(`devflow.${key}`, values[key]);
    } catch { /* a private window without storage: the server still has them */ }
  }

  try {
    accept({ theme: localStorage.getItem("devflow.theme"), language: localStorage.getItem("devflow.language") });
  } catch { /* as above */ }
  apply();
  return {
    values, theme, language,
    set(from) {
      const changed = accept(from);
      if (changed) { save(); apply(); }
      return changed;
    },
    onSystemTheme(fn) { dark.addEventListener("change", () => { apply(); fn(); }); },
  };
})();
