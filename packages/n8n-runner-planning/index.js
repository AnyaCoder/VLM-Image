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

defineLazyExport(api, "applyPlannerOutput", () => require("./apply-planner-output").applyPlannerOutput);
defineLazyExport(
  api,
  "findPlanIssueDetail",
  () => require("./apply-planner-output").findPlanIssueDetail
);
defineLazyExport(api, "findPlanIssue", () => require("./apply-planner-output").findPlanIssue);
defineLazyExport(api, "applyPlannerReview", () => require("./planner-review").applyPlannerReview);
defineLazyExport(
  api,
  "shouldSkipPlannerReflection",
  () => require("./planner-review").shouldSkipPlannerReflection
);

module.exports = api;
