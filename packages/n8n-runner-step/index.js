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

defineLazyExport(api, "buildEnabledToolNameSet", () => require("./current-step").buildEnabledToolNameSet);
defineLazyExport(api, "getRemainingSteps", () => require("./current-step").getRemainingSteps);
defineLazyExport(api, "parseStepSemantics", () => require("./current-step").parseStepSemantics);
defineLazyExport(api, "selectCurrentStep", () => require("./current-step").selectCurrentStep);
defineLazyExport(api, "buildToolRecallRequest", () => require("./tool-recall").buildToolRecallRequest);
defineLazyExport(api, "applyToolRecall", () => require("./apply-tool-recall").applyToolRecall);

module.exports = api;
