"use strict";

const { applyToolSelection } = require("./current-step");
const { extractToolRecallSelection } = require("./tool-recall");

function applyToolRecall(state, responsePayload) {
  const { candidateNames, context } = extractToolRecallSelection(responsePayload);
  return applyToolSelection(state, candidateNames, context);
}

module.exports = {
  applyToolRecall
};
