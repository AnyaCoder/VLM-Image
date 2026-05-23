const { advanceAfterToolRun } = require("n8n-runner-runtime");

const item = $input.first();

return [
  {
    json: advanceAfterToolRun(item.json),
    binary: item.binary ?? {}
  }
];
