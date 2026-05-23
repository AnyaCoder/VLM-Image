const { buildToolRecallRequest } = require("n8n-runner-step");

const item = $input.first();

return [
  {
    json: buildToolRecallRequest(item.json),
    binary: item.binary ?? {}
  }
];
