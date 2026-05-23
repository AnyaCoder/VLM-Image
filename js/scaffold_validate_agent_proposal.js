const {
  PROPOSAL_SOURCE_AGENT
} = require("n8n-runner-foundation");
const { validateProposalFromPayload } = require("n8n-runner-runtime");

const proposalItem = $input.first();
const stateItem = $("Apply Tool Recall").first();

return [
  {
    json: validateProposalFromPayload(
      stateItem.json,
      proposalItem.json,
      PROPOSAL_SOURCE_AGENT
    ),
    binary: stateItem.binary ?? proposalItem.binary ?? {}
  }
];
