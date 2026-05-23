const { applyPlannerOutput } = require("n8n-runner-planning");

const plannerItem = $input.first();
const stateItem = $("Planner Context").first();

return [
  {
    json: applyPlannerOutput(stateItem.json, plannerItem.json),
    binary: stateItem.binary ?? plannerItem.binary ?? {}
  }
];
