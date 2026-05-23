"use strict";

const {
  normalizeScaffoldState,
  patchState,
  s,
  stepId
} = require("../n8n-runner-foundation");
const { appendTrace, buildObservation } = require("./execution-shared");

function advanceBlockedState(state) {
  const current = normalizeScaffoldState(state);
  const currentStep = current.scaffold.current;
  const reason = s(current.runtime.decision.blocked_reason || current.scaffold.validation.reason);
  const stepNumber = stepId(currentStep.step_id);
  const next = patchState(current, {
    agent: {
      step: current.agent.step + 1,
      plan: {
        current: ""
      },
      memory: {
        summary: `Blocked at Step ${stepNumber}`,
        last_observation: buildObservation({
          step_id: stepNumber,
          action: "blocked",
          action_input: {},
          status: "blocked",
          error: reason
        }),
        last_error: reason,
        replan_reason: reason
      },
      flags: {
        needs_replan: true,
        replan_count: current.agent.flags.replan_count + 1
      }
    },
    runtime: {
      decision: {
        type: "blocked",
        action: "",
        action_input: {},
        blocked_reason: reason
      }
    }
  });

  return appendTrace(next, `Blocked at Step ${stepNumber}: ${reason}`);
}

module.exports = {
  advanceBlockedState
};
