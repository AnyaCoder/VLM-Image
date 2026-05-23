"use strict";

const { normalizeScaffoldState, arr, obj, s } = require("../n8n-runner-foundation");
const { readToolDocuments } = require("../n8n-runner-tools");

function summarizeResult(entry) {
  if (typeof entry.value === "number") {
    return `Step ${entry.step_id}: numeric result ${entry.value}`;
  }

  if (typeof entry.value === "string" && entry.value) {
    return `Step ${entry.step_id}: text result ${entry.value}`;
  }

  if (((entry.value || {}).image || {}).data_url) {
    return `Step ${entry.step_id}: image result`;
  }

  return `Step ${entry.step_id}: structured result`;
}

function buildToolRecallQuery(state) {
  const current = normalizeScaffoldState(state);
  const availableResults = arr(current.agent.results.unconsumed).map(summarizeResult).join("\n");

  return [
    `Original task: ${current.request.text || "(none)"}`,
    `Current step: ${current.agent.plan.current || "(none)"}`,
    `Current step kind: ${((current.scaffold || {}).current || {}).kind || "generic"}`,
    `Visible image source: ${((current.runtime || {}).image_context || {}).source || "(none)"}`,
    `Available grounded results:\n${availableResults || "(none)"}`,
    "Retrieve the most relevant tools for exactly one next grounded action."
  ].join("\n\n");
}

function buildToolRecallRequest(state) {
  const current = normalizeScaffoldState(state);

  return {
    state: current,
    retrieval_request: {
      collection: "scaffold-tools",
      query: buildToolRecallQuery(current),
      top_k: 3,
      normalize: true,
      documents: readToolDocuments()
    }
  };
}

function extractToolRecallSelection(responsePayload) {
  const results = arr(obj(responsePayload).results);
  const candidateNames = results
    .map((entry) => s(obj(obj(entry).metadata).tool_name))
    .filter(Boolean);
  const context = results
    .map((entry) => {
      const toolName = s(obj(obj(entry).metadata).tool_name);
      const score = Number(obj(entry).score);
      return toolName && Number.isFinite(score) ? `${toolName}(${score.toFixed(4)})` : toolName;
    })
    .filter(Boolean)
    .join(", ");

  return {
    candidateNames,
    context
  };
}

module.exports = {
  buildToolRecallQuery,
  buildToolRecallRequest,
  extractToolRecallSelection
};
