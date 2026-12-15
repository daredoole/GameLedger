import { readFileSync } from "node:fs";
// Write the coverage report and fail the run below 100%.
import MCR from "monocart-coverage-reports";
import { coverageOptions, thresholds } from "./coverage.mjs";

export default async function globalTeardown() {
  const results = await MCR(coverageOptions).generate();
  if (!results) throw new Error("No panel coverage was collected");
  const short = Object.entries(thresholds)
    .filter(([metric, need]) => results.summary[metric] && results.summary[metric].pct < need)
    .map(([metric]) => `${metric} ${results.summary[metric].pct}% (${results.summary[metric].uncovered} uncovered)`);
  if (short.length && !process.env.UI_COVERAGE_REPORT_ONLY) {
    // Keep CI useful even when no Playwright trace is produced.
    let file;
    for (const row of readFileSync(coverageOptions.outputDir + "/lcov.info", "utf8").split("\n")) {
      if (row.startsWith("SF:")) file = row.slice(3);
      if (/^(DA:\d+,0|BRDA:\d+,\d+,\d+,(0|-))$/.test(row)) console.error(file, row);
    }
    throw new Error(`Panel coverage below 100%: ${short.join(", ")}. Open coverage-ui/index.html for details.`);
  }
}
