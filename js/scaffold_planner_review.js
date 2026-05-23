const {
  applyPlannerReview,
  shouldSkipPlannerReflection
} = require("n8n-runner-planning");

const reflectionItem = $input.first();
const stateItem = $("Planner Output").first();
const state = stateItem.json;
const payload = shouldSkipPlannerReflection(state)
  ? {
      reflection_note: "Deterministic planner validation accepted this formal task.",
      replan_reason: ""
    }
  : reflectionItem.json;

return [
  {
    json: applyPlannerReview(state, payload),
    binary: stateItem.binary ?? reflectionItem.binary ?? {}
  }
];
