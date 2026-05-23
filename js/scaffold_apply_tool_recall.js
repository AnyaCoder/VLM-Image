const { applyToolRecall } = require("n8n-runner-step");

const responseItem = $input.first();
const requestItem = $("Build Tool Recall Request").first();

return [
  {
    json: applyToolRecall(requestItem.json.state, responseItem.json),
    binary: requestItem.binary ?? responseItem.binary ?? {}
  }
];
