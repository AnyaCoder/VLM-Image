"use strict";

const {
  DIRECT_ANSWER_ACTION,
  normalizeScaffoldState,
  patchState,
  obj,
  s,
  stepId,
  uniqIntegers,
  uniqStrings
} = require("../n8n-runner-foundation");
const { extractToolValue } = require("../n8n-runner-tools");
const { appendTrace, buildObservation } = require("./execution-shared");

function advanceAfterToolRun(state) {
  const current = normalizeScaffoldState(state);
  const toolRun = obj(current.runtime.tool_run);
  const currentStep = current.scaffold.current;
  const stepText = s(currentStep.step_text, current.agent.plan.current);
  const stepNumber = stepId(currentStep.step_id);
  const consumes = uniqIntegers(current.scaffold.validation.expected_consumes_step_ids);

  if (toolRun.status !== "success" && toolRun.status !== "skipped") {
    return current;
  }

  const action = s(obj(toolRun.output).action, DIRECT_ANSWER_ACTION);
  const remainingResults = current.agent.results.unconsumed.filter(
    (entry) => !consumes.includes(stepId(entry.step_id))
  );
  const value = extractToolValue(action, obj(obj(toolRun.output).tool_output));
  const next = patchState(current, {
    agent: {
      step: current.agent.step + 1,
      plan: {
        current: "",
        completed: uniqStrings(current.agent.plan.completed.concat(stepText))
      },
      results: {
        unconsumed: remainingResults.concat({
          step_id: stepNumber,
          subtask: stepText,
          tool: action,
          value
        }),
        final: current.agent.results.final
      },
      memory: {
        summary: `Completed Step ${stepNumber}`,
        last_observation: buildObservation({
          step_id: stepNumber,
          action,
          action_input: obj(toolRun.output).action_input,
          status: toolRun.status,
          error: ""
        }),
        last_error: "",
        replan_reason: ""
      },
      flags: {
        needs_replan: false
      }
    }
  });

  return appendTrace(next, `Completed Step ${stepNumber}.`);
}

module.exports = {
  advanceAfterToolRun
};
