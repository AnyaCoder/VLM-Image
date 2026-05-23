const { applyGate } = require("n8n-runner-runtime");

const item = $input.first();

return [
  {
    json: applyGate(item.json),
    binary: item.binary ?? {}
  }
];
