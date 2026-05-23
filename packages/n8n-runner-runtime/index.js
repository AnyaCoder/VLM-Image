"use strict";

function defineLazyExport(target, exportName, loader) {
  Object.defineProperty(target, exportName, {
    enumerable: true,
    configurable: false,
    get() {
      return loader();
    }
  });
}

const api = {};

defineLazyExport(
  api,
  "validateProposalFromPayload",
  () => require("./validate-proposal-from-payload").validateProposalFromPayload
);
defineLazyExport(
  api,
  "executeValidatedDecision",
  () => require("./execute-validated-decision").executeValidatedDecision
);
defineLazyExport(
  api,
  "advanceAfterToolRun",
  () => require("./advance-after-tool-run").advanceAfterToolRun
);
defineLazyExport(
  api,
  "advanceBlockedState",
  () => require("./advance-blocked-state").advanceBlockedState
);
defineLazyExport(api, "applyGate", () => require("./apply-gate").applyGate);
defineLazyExport(
  api,
  "buildScaffoldFinalAnswer",
  () => require("./build-scaffold-final-answer").buildScaffoldFinalAnswer
);

module.exports = api;
