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
    throw new Error(`Panel coverage below 100%: ${short.join(", ")}. Open coverage-ui/index.html for details.`);
  }
}
