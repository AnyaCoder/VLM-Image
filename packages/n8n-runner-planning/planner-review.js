"use strict";

const {
  PLANNING_STATUS_ACCEPTED,
  PLANNING_STATUS_BLOCKED,
  PLANNING_STATUS_NEEDS_REPLAN
} = require("../n8n-runner-foundation");
const {
  normalizeScaffoldState,
  patchState,
  pickPayload,
  s
} = require("../n8n-runner-foundation");

function shouldSkipPlannerReflection(state) {
  const current = normalizeScaffoldState(state);
  return (
    current.runtime.planning.status === PLANNING_STATUS_ACCEPTED &&
    !s(current.runtime.planning.reason)
  );
}

function applyPlannerReview(state, payload) {
  const current = normalizeScaffoldState(state);
  const source = pickPayload(payload);
  const replanReason = s(source.replan_reason);

  if (!replanReason) {
    return patchState(current, {
      agent: {
        flags: {
          needs_replan: false,
          replan_count: 0
        },
        memory: {
          replan_reason: ""
        }
      },
      runtime: {
        planning: {
          status: PLANNING_STATUS_ACCEPTED,
          reason: "",
          note: s(source.reflection_note)
        },
        reflection: {
          note: s(source.reflection_note),
          mode: "reviewed"
        }
      }
    });
  }

  const replanCount = current.agent.flags.replan_count + 1;
  const reachedLimit = replanCount > current.scaffold.planner.max_replans;

  return patchState(current, {
    agent: {
      flags: {
        needs_replan: !reachedLimit,
        replan_count: replanCount
      },
      memory: {
        last_error: reachedLimit ? replanReason : "",
        replan_reason: replanReason
      }
    },
    runtime: {
      planning: {
        status: reachedLimit ? PLANNING_STATUS_BLOCKED : PLANNING_STATUS_NEEDS_REPLAN,
        reason: replanReason,
        note: s(source.reflection_note)
      },
      reflection: {
        note: s(source.reflection_note),
        mode: "reviewed"
      }
    }
  });
}

module.exports = {
  applyPlannerReview,
  shouldSkipPlannerReflection
};
