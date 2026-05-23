"use strict";

const {
  PLANNING_STATUS_BLOCKED,
  normalizeScaffoldState
} = require("../n8n-runner-foundation");

function buildScaffoldFinalAnswer(state) {
  const current = normalizeScaffoldState(state);

  if (current.runtime.decision.type === "blocked" && current.runtime.decision.blocked_reason) {
    return `无法继续：${current.runtime.decision.blocked_reason}`;
  }

  if (current.runtime.planning.status === PLANNING_STATUS_BLOCKED && current.runtime.planning.reason) {
    return `无法继续：${current.runtime.planning.reason}`;
  }

  const numericResults = current.agent.results.unconsumed
    .map((entry) => entry.value)
    .filter((value) => typeof value === "number" && Number.isFinite(value));

  if (numericResults.length > 0) {
    return String(numericResults[numericResults.length - 1]);
  }

  const textResults = current.agent.results.unconsumed
    .map((entry) => entry.value)
    .filter((value) => typeof value === "string" && value);

  if (textResults.length > 0) {
    return textResults[textResults.length - 1];
  }

  return "";
}

module.exports = {
  buildScaffoldFinalAnswer
};
