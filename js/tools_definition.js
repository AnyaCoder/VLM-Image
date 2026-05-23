const { executeValidatedDecision } = require("n8n-runner-runtime");

const item = $input.first();

return (async () => {
  return [
    {
      json: await executeValidatedDecision(item.json),
      binary: item.binary ?? {}
    }
  ];
})();
