"use strict";

const { createEmptyProposal, normalizeScaffoldState, patchState, arr, obj, s, uniqStrings } =
  require("../n8n-runner-foundation");
const { buildImageInspectionGrounding } = require("./image-grounding");
const {
  parseBaseStepSemantics,
  resolveActiveImageContext
} = require("../n8n-runner-tools");
const {
  buildToolGrounding,
  createToolCatalog,
  enrichStepSemantics,
  matchToolAdapters
} = require("../n8n-runner-tools");

function parseStepSemantics(stepText) {
  return enrichStepSemantics(parseBaseStepSemantics(stepText));
}

function getRemainingSteps(state) {
  const current = normalizeScaffoldState(state);
  const completed = new Set(current.agent.plan.completed);
  return current.agent.plan.steps.filter((step) => !completed.has(step));
}

function buildEnabledToolNameSet(state) {
  const current = normalizeScaffoldState(state);
  const names = arr(current.catalog.tools).map((tool) => s(obj(tool).name)).filter(Boolean);
  return names.length > 0 ? new Set(names) : null;
}

function buildFallbackCandidateNames(state, semantics) {
  const enabledToolNames = buildEnabledToolNameSet(state);
  const fallbackNames = enabledToolNames
    ? [...enabledToolNames]
    : createToolCatalog().map((tool) => s(obj(tool).name)).filter(Boolean);
  const matchedAdapters = matchToolAdapters(semantics, enabledToolNames);

  return matchedAdapters.length > 0
    ? matchedAdapters.map((adapter) => adapter.name)
    : fallbackNames;
}

function buildToolSelection(candidateNames, context) {
  const normalizedCandidateNames = uniqStrings(candidateNames);

  return {
    candidate_names: normalizedCandidateNames,
    context: s(context) || normalizedCandidateNames.join(", ")
  };
}

function mergeGroundings(entries) {
  const groundedEntries = arr(entries).filter(Boolean);

  if (groundedEntries.length === 0) {
    return {
      mode: "",
      allowed_decisions: [],
      options: []
    };
  }

  const modes = [];
  const decisions = [];
  const options = [];

  for (const entry of groundedEntries) {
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

function buildActionGrounding(state, semantics, candidateNames, imageContext) {
  const availableNames =
    Array.isArray(candidateNames) && candidateNames.length > 0
      ? new Set(candidateNames)
      : buildEnabledToolNameSet(state);
  const toolGrounding = buildToolGrounding(state, semantics, availableNames);
  const imageGrounding = buildImageInspectionGrounding(semantics, imageContext);

  return mergeGroundings([toolGrounding, imageGrounding]);
}

function buildStepContext(state) {
  const current = normalizeScaffoldState(state);
  const currentStep = current.agent.plan.current || getRemainingSteps(current)[0] || "";
  const semantics = parseStepSemantics(currentStep);
  const imageContext = resolveActiveImageContext(current, semantics);
  const candidateNames = buildFallbackCandidateNames(current, semantics);

  return {
    current,
    currentStep,
    semantics,
    imageContext,
    candidateNames,
    toolSelection: buildToolSelection(candidateNames, ""),
    actionGrounding: buildActionGrounding(current, semantics, candidateNames, imageContext)
  };
}

function buildCurrentStepPatch(semantics, imageContext, toolSelection, actionGrounding) {
  return {
    runtime: {
      image_context: imageContext,
      tool_selection: toolSelection,
      action_grounding: actionGrounding,
      decision: {
        type: "",
        action: "",
        action_input: {},
        blocked_reason: ""
      },
      tool_run: {
        status: "",
        output: null,
        error: ""
      }
    },
    scaffold: {
      current: semantics,
      proposal: createEmptyProposal(),
      validation: {
        status: "",
        reason: "",
        repair_hint: "",
        expected_consumes_step_ids: [],
        normalized_decision: {}
      }
    }
  };
}

function selectCurrentStep(state) {
  const { current, currentStep, semantics, imageContext, toolSelection, actionGrounding } =
    buildStepContext(state);

  return patchState(current, {
    agent: {
      plan: {
        current: currentStep
      }
    },
    ...buildCurrentStepPatch(semantics, imageContext, toolSelection, actionGrounding)
  });
}

function applyToolSelection(state, candidateNames, context) {
  const { current, semantics, imageContext } = buildStepContext(state);
  const normalizedCandidateNames = uniqStrings(candidateNames);
  const effectiveCandidateNames =
    normalizedCandidateNames.length > 0
      ? normalizedCandidateNames
      : buildFallbackCandidateNames(current, semantics);
  const toolSelection = buildToolSelection(effectiveCandidateNames, context);
  const actionGrounding = buildActionGrounding(
    current,
    semantics,
    effectiveCandidateNames,
    imageContext
  );

  return patchState(current, buildCurrentStepPatch(semantics, imageContext, toolSelection, actionGrounding));
}

module.exports = {
  applyToolSelection,
  buildEnabledToolNameSet,
  buildStepContext,
  getRemainingSteps,
  parseStepSemantics,
  selectCurrentStep
};
