import MCR from "monocart-coverage-reports";
import { coverageOptions } from "./coverage.mjs";

export default async function globalSetup() {
  MCR(coverageOptions).cleanCache();
}
