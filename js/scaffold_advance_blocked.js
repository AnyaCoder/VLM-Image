const { advanceBlockedState } = require("n8n-runner-runtime");

const item = $input.first();

return [
  {
    json: advanceBlockedState(item.json),
    binary: item.binary ?? {}
  }
];
