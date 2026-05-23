const {
  PLANNING_STATUS_BLOCKED,
  PLANNING_STATUS_NEEDS_REPLAN,
  normalizeScaffoldState,
  s
} = require("n8n-runner-foundation");
const { shouldSkipPlannerReflection } = require("n8n-runner-planning");

const item = $input.first();
const state = normalizeScaffoldState(item.json);
const planningStatus = state.runtime.planning.status;
const hasPlanningFeedback =
  planningStatus === PLANNING_STATUS_NEEDS_REPLAN ||
  planningStatus === PLANNING_STATUS_BLOCKED;
const skipReflection = shouldSkipPlannerReflection(state);

return [
  {
    json: {
      ...state,
      planner_feedback: {
        skip_reflection: skipReflection,
        has_feedback: Boolean(
          state.agent.flags.needs_replan ||
            hasPlanningFeedback ||
            s(state.agent.memory.replan_reason)
        ),
        previous_plan: state.agent.plan.steps,
        reflection_note: hasPlanningFeedback ? s(state.runtime.planning.note) : "",
        replan_reason: hasPlanningFeedback
          ? s(state.runtime.planning.reason)
          : s(state.agent.memory.replan_reason)
      }
    },
    binary: item.binary ?? {}
  }
];
