const { selectCurrentStep } = require("n8n-runner-step");

const item = $input.first();

return [
  {
    json: selectCurrentStep(item.json),
    binary: item.binary ?? {}
  }
];
