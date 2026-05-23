"use strict";

const { PLANNING_STATUS_BLOCKED, normalizeScaffoldState, patchState } =
  require("../n8n-runner-foundation");
const { getRemainingSteps } = require("../n8n-runner-step");

function applyGate(state) {
  const current = normalizeScaffoldState(state);
  const remainingSteps = getRemainingSteps(current);

  if (current.runtime.planning.status === PLANNING_STATUS_BLOCKED) {
    return patchState(current, {
      runtime: {
        gate: {
          status: "ready",
          reason: current.runtime.planning.reason || "Planner blocked."
        }
      }
    });
  }

  if (current.runtime.decision.type === "blocked") {
    return patchState(current, {
      runtime: {
        gate: {
          status:
            current.agent.flags.replan_count > current.scaffold.planner.max_replans ? "ready" : "replan",
          reason: current.runtime.decision.blocked_reason || "Current step blocked."
        }
      }
    });
  }

  if (current.agent.step >= current.agent.max_steps) {
    return patchState(current, {
      runtime: {
        gate: {
          status: "ready",
          reason: `Reached max steps ${current.agent.max_steps}.`
        }
      }
    });
  }

  if (current.agent.flags.needs_replan) {
    return patchState(current, {
      runtime: {
        gate: {
          status:
            current.agent.flags.replan_count > current.scaffold.planner.max_replans ? "ready" : "replan",
          reason: current.agent.memory.replan_reason || "Replan requested."
        }
      }
    });
  }

  if (remainingSteps.length === 0) {
    return patchState(current, {
      runtime: {
        gate: {
          status: "ready",
          reason: "All planned steps are completed."
        }
      }
    });
  }

  return patchState(current, {
    runtime: {
      gate: {
        status: "continue",
        reason: `${remainingSteps.length} planned step(s) remain.`
      }
    }
  });
}

module.exports = {
  applyGate
};
