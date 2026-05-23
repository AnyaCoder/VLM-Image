const {
  PROPOSAL_SOURCE_REPAIR
} = require("n8n-runner-foundation");
const { validateProposalFromPayload } = require("n8n-runner-runtime");

const proposalItem = $input.first();
const stateItem = $("Repair Has Active Image?").first();

return [
  {
    json: validateProposalFromPayload(
      stateItem.json,
      proposalItem.json,
      PROPOSAL_SOURCE_REPAIR
    ),
    binary: stateItem.binary ?? proposalItem.binary ?? {}
  }
];
