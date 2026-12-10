// Coverage of the shipped panel and card scripts, from Chromium's V8 coverage. Every line, branch and function is required.
export const coverageOptions = {
  name: "GameLedger panel coverage",
  outputDir: "./coverage-ui",
  reports: ["console-summary", "v8", "lcovonly", "json-summary", "json"],
  entryFilter: (entry) => /\/game-ledger-(panel|cards)\.js(\?|$)/.test(entry.url),
  sourceFilter: (path) => /game-ledger-(panel|cards)\.js$/.test(path),
};

export const thresholds = { bytes: 100, lines: 100, functions: 100, branches: 100, statements: 100 };
