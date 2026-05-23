"use strict";

const { DIRECT_ANSWER_ACTION, normalizeScaffoldState, patchState, obj, s } =
  require("../n8n-runner-foundation");
const { executeTool } = require("../n8n-runner-tools");

async function executeValidatedDecision(state) {
  const current = normalizeScaffoldState(state);
  const decision = obj(current.runtime.decision);

  if (decision.type === "skip") {
    return patchState(current, {
      runtime: {
        tool_run: {
          status: "skipped",
          output: {
            action: DIRECT_ANSWER_ACTION,
            action_input: decision.action_input,
            tool_output: {
              result: obj(decision.action_input.skip_result).answer
            }
          },
          error: ""
        }
      }
    });
  }

  if (decision.type !== "call_tool") {
    throw new Error("No validated runtime decision is available for execution.");
  }

  const action = s(decision.action);
  const actionInput = obj(decision.action_input);

  try {
    const toolOutput = await executeTool(action, current, actionInput);

    return patchState(current, {
      runtime: {
        tool_run: {
          status: "success",
          output: {
            action,
            action_input: actionInput,
            tool_output: toolOutput
          },
          error: ""
        }
      }
    });
  } catch (error) {
    return patchState(current, {
      runtime: {
        tool_run: {
          status: "error",
          output: {
            action,
            action_input: actionInput,
            tool_output: null
          },
          error: error instanceof Error ? error.message : String(error)
        }
      }
    });
  }
}

async function applyToolDecision(state) {
  return executeValidatedDecision(state);
}

module.exports = {
  applyToolDecision,
  executeValidatedDecision
};
