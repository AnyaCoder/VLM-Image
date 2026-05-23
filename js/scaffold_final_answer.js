const { buildScaffoldFinalAnswer } = require("n8n-runner-runtime");

const item = $input.first();

return [
  {
    json: {
      answer: buildScaffoldFinalAnswer(item.json)
    },
    binary: item.binary ?? {}
  }
];
