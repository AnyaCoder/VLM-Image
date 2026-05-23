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

defineLazyExport(api, "parsePlanStep", () => require("./step-language").parsePlanStep);
defineLazyExport(
  api,
  "parseBaseStepSemantics",
  () => require("./step-language").parseBaseStepSemantics
);
defineLazyExport(api, "readToolDocuments", () => require("./tool-documents").readToolDocuments);
defineLazyExport(
  api,
  "resolveActiveImageContext",
  () => require("./tool-helpers").resolveActiveImageContext
);
defineLazyExport(api, "buildToolGrounding", () => require("./tool-registry").buildToolGrounding);
defineLazyExport(api, "createToolCatalog", () => require("./tool-registry").createToolCatalog);
defineLazyExport(api, "enrichStepSemantics", () => require("./tool-registry").enrichStepSemantics);
defineLazyExport(api, "executeTool", () => require("./tool-registry").executeTool);
defineLazyExport(api, "extractToolValue", () => require("./tool-registry").extractToolValue);
defineLazyExport(api, "findToolAdapter", () => require("./tool-registry").findToolAdapter);
defineLazyExport(api, "matchToolAdapters", () => require("./tool-registry").matchToolAdapters);

module.exports = api;
