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

defineLazyExport(api, "DEFAULT_IMAGE_NAME", () => require("./constants").DEFAULT_IMAGE_NAME);
defineLazyExport(api, "DEFAULT_MAX_REPLANS", () => require("./constants").DEFAULT_MAX_REPLANS);
defineLazyExport(api, "DEFAULT_MAX_STEPS", () => require("./constants").DEFAULT_MAX_STEPS);
defineLazyExport(api, "DIRECT_ANSWER_ACTION", () => require("./constants").DIRECT_ANSWER_ACTION);
defineLazyExport(api, "PLAN_STEP_PATTERN", () => require("./constants").PLAN_STEP_PATTERN);
defineLazyExport(
  api,
  "PLANNING_STATUS_ACCEPTED",
  () => require("./constants").PLANNING_STATUS_ACCEPTED
);
defineLazyExport(
  api,
  "PLANNING_STATUS_BLOCKED",
  () => require("./constants").PLANNING_STATUS_BLOCKED
);
defineLazyExport(api, "PLANNING_STATUS_IDLE", () => require("./constants").PLANNING_STATUS_IDLE);
defineLazyExport(
  api,
  "PLANNING_STATUS_NEEDS_REPLAN",
  () => require("./constants").PLANNING_STATUS_NEEDS_REPLAN
);
defineLazyExport(api, "PROPOSAL_SOURCE_AGENT", () => require("./constants").PROPOSAL_SOURCE_AGENT);
defineLazyExport(
  api,
  "PROPOSAL_SOURCE_REPAIR",
  () => require("./constants").PROPOSAL_SOURCE_REPAIR
);

defineLazyExport(api, "arr", () => require("./utils").arr);
defineLazyExport(api, "clone", () => require("./utils").clone);
defineLazyExport(api, "mergeDeep", () => require("./utils").mergeDeep);
defineLazyExport(api, "n", () => require("./utils").n);
defineLazyExport(api, "obj", () => require("./utils").obj);
defineLazyExport(api, "parseDataUrl", () => require("./utils").parseDataUrl);
defineLazyExport(api, "pickPayload", () => require("./utils").pickPayload);
defineLazyExport(api, "s", () => require("./utils").s);
defineLazyExport(api, "stepId", () => require("./utils").stepId);
defineLazyExport(api, "uniqIntegers", () => require("./utils").uniqIntegers);
defineLazyExport(api, "uniqStrings", () => require("./utils").uniqStrings);

defineLazyExport(api, "createEmptyProposal", () => require("./proposal").createEmptyProposal);
defineLazyExport(api, "normalizeProposal", () => require("./proposal").normalizeProposal);
defineLazyExport(api, "readProposalPayload", () => require("./proposal").readProposalPayload);

defineLazyExport(api, "buildImageRequest", () => require("./input-image").buildImageRequest);
defineLazyExport(api, "selectInputImage", () => require("./input-image").selectInputImage);

defineLazyExport(api, "createInitialState", () => require("./state").createInitialState);
defineLazyExport(api, "createScaffoldState", () => require("./state").createScaffoldState);
defineLazyExport(
  api,
  "normalizeScaffoldState",
  () => require("./state").normalizeScaffoldState
);
defineLazyExport(api, "patchState", () => require("./state").patchState);

module.exports = api;
