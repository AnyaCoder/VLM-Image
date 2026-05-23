"use strict";

const fs = require("node:fs");
const path = require("node:path");

const { matchesImageInspectionStep } = require("./step-language");
const { extractFallbackToolValue } = require("./tool-helpers");
const {
  arr,
  clone,
  mergeDeep,
  n,
  obj,
  s,
  uniqStrings
} = require("../n8n-runner-foundation");

let cachedAdapters = null;

function validateToolAdapter(adapter, filePath) {
  const definition = obj(adapter.definition);
  const name = s(adapter.name);
  const definitionName = s(definition.name);

  if (!name) {
    throw new Error(`Tool adapter ${filePath} must export a non-empty name`);
  }

  if (!definitionName) {
    throw new Error(`Tool adapter ${filePath} must export definition.name`);
  }

  if (definitionName !== name) {
    throw new Error(`Tool adapter ${filePath} has mismatched name and definition.name`);
  }

  if (typeof adapter.execute !== "function") {
    throw new Error(`Tool adapter ${filePath} must export execute`);
  }
}

function loadToolAdapters() {
  if (cachedAdapters) {
    return cachedAdapters;
  }

  const directory = path.join(__dirname, "tools");
  const files = fs
    .readdirSync(directory)
    .filter((fileName) => fileName.endsWith(".js"))
    .sort();

  cachedAdapters = files
    .map((fileName) => {
      const adapter = require(path.join(directory, fileName));
      validateToolAdapter(adapter, fileName);
      return adapter;
    })
    .sort((left, right) => {
      const priorityDiff = n(left.priority, 100) - n(right.priority, 100);

      if (priorityDiff !== 0) {
        return priorityDiff;
      }

      return s(left.name).localeCompare(s(right.name));
    });

  return cachedAdapters;
}

function getToolAdapters() {
  return loadToolAdapters();
}

function findToolAdapter(toolName) {
  const normalizedName = s(toolName);
  return getToolAdapters().find((adapter) => s(adapter.name) === normalizedName) || null;
}

function createToolCatalog() {
  return getToolAdapters().map((adapter) => clone(adapter.definition));
}

function createAvailableNameSet(availableToolNames) {
  if (!availableToolNames) {
    return null;
  }

  if (availableToolNames instanceof Set) {
    return new Set([...availableToolNames].map((value) => s(value)).filter(Boolean));
  }

  const normalizedNames = uniqStrings(availableToolNames);
  return normalizedNames.length > 0 ? new Set(normalizedNames) : null;
}

function matchToolAdapters(semantics, availableToolNames) {
  const availability = createAvailableNameSet(availableToolNames);

  return getToolAdapters().filter((adapter) => {
    if (availability && !availability.has(adapter.name)) {
      return false;
    }

    if (typeof adapter.matchesStep !== "function") {
      return false;
    }

    return adapter.matchesStep(semantics) === true;
  });
}

function enrichStepSemantics(baseSemantics) {
  const matches = matchToolAdapters(baseSemantics, null);
  const primary = matches[0] || null;
  let semantics = {
    ...baseSemantics,
    kind: primary ? s(primary.kind, "generic") : matchesImageInspectionStep(baseSemantics.step_body) ? "image_inspection" : "generic",
    preferred_tools: matches.map((adapter) => adapter.name)
  };

  for (const adapter of matches) {
    if (typeof adapter.enrichSemantics === "function") {
      semantics = mergeDeep(semantics, adapter.enrichSemantics(semantics));
    }
  }

  return {
    ...semantics,
    preferred_tools: matches.map((adapter) => adapter.name)
  };
}

function buildToolGrounding(state, semantics, availableToolNames) {
  const matches = matchToolAdapters(semantics, availableToolNames);
  const grounded = matches
    .map((adapter) =>
      typeof adapter.buildGrounding === "function" ? adapter.buildGrounding({ state, semantics }) : null
    )
    .filter(Boolean);

  if (grounded.length === 0) {
    return {
      mode: "",
      allowed_decisions: [],
      options: []
    };
  }

  const modes = [];
  const decisions = [];
  const options = [];

  for (const entry of grounded) {
    const mode = s(entry.mode);

    if (mode) {
      modes.push(mode);
    }

    decisions.push(...arr(entry.allowed_decisions).map((value) => s(value)).filter(Boolean));
    options.push(...arr(entry.options).map((value) => obj(value)));
  }

  return {
    mode: uniqStrings(modes).join(", "),
    allowed_decisions: uniqStrings(decisions),
    options
  };
}

async function executeTool(action, state, actionInput) {
  const adapter = findToolAdapter(action);

  if (!adapter) {
    throw new Error(`Unsupported action: ${s(action)}`);
  }

  return adapter.execute({
    state,
    actionInput
  });
}

function extractToolValue(action, toolOutput) {
  const adapter = findToolAdapter(action);

  if (adapter && typeof adapter.extractValue === "function") {
    return adapter.extractValue(toolOutput);
  }

  return extractFallbackToolValue(toolOutput);
}

module.exports = {
  buildToolGrounding,
  createToolCatalog,
  enrichStepSemantics,
  executeTool,
  extractToolValue,
  findToolAdapter,
  getToolAdapters,
  matchToolAdapters
};
