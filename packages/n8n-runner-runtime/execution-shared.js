"use strict";

const {
  normalizeScaffoldState,
  patchState,
  obj,
  s,
  stepId
} = require("../n8n-runner-foundation");

function buildObservation(input) {
  const source = obj(input);

  return JSON.stringify({
    step_id: stepId(source.step_id),
    action: s(source.action),
    action_input: obj(source.action_input),
    status: s(source.status),
    error: source.error ? String(source.error) : null
  });
}

function appendTrace(state, line) {
  const current = normalizeScaffoldState(state);

  return patchState(current, {
    agent: {
      memory: {
        trace: current.agent.memory.trace.concat(s(line)).filter(Boolean).slice(-12)
      }
    }
  });
}

module.exports = {
  appendTrace,
  buildObservation
};
