"use strict";

const {
  DEFAULT_IMAGE_NAME,
  DEFAULT_MAX_REPLANS,
  DEFAULT_MAX_STEPS,
  PLANNING_STATUS_IDLE
} = require("./constants");
const {
  arr,
  mergeDeep,
  n,
  obj,
  s,
  stepId,
  uniqIntegers,
  uniqStrings
} = require("./utils");
const { createEmptyProposal, normalizeProposal } = require("./proposal");

function normalizeResults(values) {
  return arr(values)
    .map((entry) => obj(entry))
    .filter((entry) => stepId(entry.step_id) > 0)
    .map((entry) => ({
      step_id: stepId(entry.step_id),
      subtask: s(entry.subtask),
      tool: s(entry.tool),
      value: entry.value ?? null
    }));
}

function normalizeState(value) {
  const source = obj(value);
  const request = obj(source.request);
  const requestImage = obj(request.image);
  const agent = obj(source.agent);
  const agentPlan = obj(agent.plan);
  const agentResults = obj(agent.results);
  const agentMemory = obj(agent.memory);
  const agentFlags = obj(agent.flags);
  const runtime = obj(source.runtime);
  const runtimeImageContext = obj(runtime.image_context);
  const runtimeToolSelection = obj(runtime.tool_selection);
  const runtimeActionGrounding = obj(runtime.action_grounding);
  const runtimeDecision = obj(runtime.decision);
  const runtimePlanning = obj(runtime.planning);
  const runtimeReflection = obj(runtime.reflection);
  const runtimeToolRun = obj(runtime.tool_run);
  const runtimeGate = obj(runtime.gate);
  const scaffold = obj(source.scaffold);
  const current = obj(scaffold.current);
  const proposal = normalizeProposal(scaffold.proposal);
  const validation = obj(scaffold.validation);

  return {
    request: {
      text: s(request.text),
      image: {
        has_image: requestImage.has_image === true,
        binary_key: s(requestImage.binary_key),
        data_url: s(requestImage.data_url),
        name: s(requestImage.name, DEFAULT_IMAGE_NAME),
        mime_type: s(requestImage.mime_type)
      }
    },
    agent: {
      step: n(agent.step, 0),
      max_steps: n(agent.max_steps, DEFAULT_MAX_STEPS),
      plan: {
        steps: arr(agentPlan.steps).map((item) => s(String(item))).filter(Boolean),
        current: s(agentPlan.current),
        completed: uniqStrings(agentPlan.completed)
      },
      results: {
        unconsumed: normalizeResults(agentResults.unconsumed),
        final: agentResults.final ?? null
      },
      memory: {
        trace: uniqStrings(agentMemory.trace),
        summary: s(agentMemory.summary),
        last_observation: s(agentMemory.last_observation, "(none)"),
        last_error: s(agentMemory.last_error),
        replan_reason: s(agentMemory.replan_reason),
        failed_action_signatures: uniqStrings(agentMemory.failed_action_signatures)
      },
      flags: {
        needs_replan: agentFlags.needs_replan === true,
        replan_count: n(agentFlags.replan_count, 0)
      }
    },
    runtime: {
      image_context: {
        data_url: s(runtimeImageContext.data_url),
        name: s(runtimeImageContext.name, DEFAULT_IMAGE_NAME),
        source: s(runtimeImageContext.source),
        source_step_id: stepId(runtimeImageContext.source_step_id)
      },
      tool_selection: {
        candidate_names: uniqStrings(runtimeToolSelection.candidate_names),
        context: s(runtimeToolSelection.context)
      },
      action_grounding: {
        mode: s(runtimeActionGrounding.mode),
        allowed_decisions: uniqStrings(runtimeActionGrounding.allowed_decisions),
        options: arr(runtimeActionGrounding.options)
      },
      decision: {
        type: s(runtimeDecision.type),
        action: s(runtimeDecision.action),
        action_input: obj(runtimeDecision.action_input),
        blocked_reason: s(runtimeDecision.blocked_reason)
      },
      planning: {
        status: s(runtimePlanning.status, PLANNING_STATUS_IDLE),
        reason: s(runtimePlanning.reason),
        note: s(runtimePlanning.note)
      },
      reflection: {
        note: s(runtimeReflection.note),
        mode: s(runtimeReflection.mode)
      },
      tool_run: {
        status: s(runtimeToolRun.status),
        output: runtimeToolRun.output ?? null,
        error: s(runtimeToolRun.error)
      },
      gate: {
        status: s(runtimeGate.status),
        reason: s(runtimeGate.reason)
      }
    },
    catalog: {
      tools: arr(obj(source.catalog).tools)
    },
    scaffold: {
      current: {
        step_id: stepId(current.step_id),
        step_text: s(current.step_text),
        step_body: s(current.step_body),
        kind: s(current.kind, "generic"),
        refs: uniqIntegers(current.refs),
        literals: arr(current.literals).map((item) => Number(item)).filter(Number.isFinite),
        arithmetic: obj(current.arithmetic),
        preferred_tools: uniqStrings(current.preferred_tools)
      },
      proposal: {
        source: proposal.source,
        thought: proposal.thought,
        selected_option_code: proposal.selected_option_code,
        decision: proposal.decision,
        direct_answer: proposal.direct_answer,
        tool_name: proposal.tool_name,
        tool_args: proposal.tool_args,
        consumes_step_ids: proposal.consumes_step_ids,
        blocked_reason: proposal.blocked_reason
      },
      validation: {
        status: s(validation.status),
        reason: s(validation.reason),
        repair_hint: s(validation.repair_hint),
        expected_consumes_step_ids: uniqIntegers(validation.expected_consumes_step_ids),
        normalized_decision: obj(validation.normalized_decision)
      },
      planner: {
        max_replans: Math.max(0, n(obj(scaffold.planner).max_replans, DEFAULT_MAX_REPLANS))
      }
    }
  };
}

function patchState(state, patch) {
  return normalizeState(mergeDeep(normalizeState(state), patch));
}

function createInitialState(input) {
  const source = obj(input);

  return normalizeState({
    request: {
      text: s(source.text),
      image: {
        has_image: source.has_image === true,
        binary_key: s(source.image_binary_key),
        data_url: s(source.image_data_url),
        name: s(source.image_name, DEFAULT_IMAGE_NAME),
        mime_type: s(source.image_mime_type)
      }
    },
    agent: {
      step: 0,
      max_steps: n(source.max_steps, DEFAULT_MAX_STEPS),
      plan: {
        steps: [],
        current: "",
        completed: []
      },
      results: {
        unconsumed: [],
        final: null
      },
      memory: {
        trace: [],
        summary: "",
        last_observation: "(none)",
        last_error: "",
        replan_reason: "",
        failed_action_signatures: []
      },
      flags: {
        needs_replan: false,
        replan_count: 0
      }
    },
    runtime: {
      image_context: {
        data_url: "",
        name: DEFAULT_IMAGE_NAME,
        source: "",
        source_step_id: 0
      },
      tool_selection: {
        candidate_names: [],
        context: ""
      },
      action_grounding: {
        mode: "",
        allowed_decisions: [],
        options: []
      },
      decision: {
        type: "",
        action: "",
        action_input: {},
        blocked_reason: ""
      },
      planning: {
        status: PLANNING_STATUS_IDLE,
        reason: "",
        note: ""
      },
      reflection: {
        note: "",
        mode: ""
      },
      tool_run: {
        status: "",
        output: null,
        error: ""
      },
      gate: {
        status: "",
        reason: ""
      }
    },
    catalog: {
      tools: []
    },
    scaffold: {
      current: {
        step_id: 0,
        step_text: "",
        step_body: "",
        kind: "generic",
        refs: [],
        literals: [],
        arithmetic: {},
        preferred_tools: []
      },
      proposal: {
        ...createEmptyProposal()
      },
      validation: {
        status: "",
        reason: "",
        repair_hint: "",
        expected_consumes_step_ids: [],
        normalized_decision: {}
      },
      planner: {
        max_replans: Math.max(0, n(source.max_replans, DEFAULT_MAX_REPLANS))
      }
    }
  });
}

function createScaffoldState(input) {
  const state = createInitialState(input);
  return patchState(state, {
    catalog: {
      tools: arr(input.tools)
    }
  });
}

module.exports = {
  createInitialState,
  createScaffoldState,
  normalizeScaffoldState: normalizeState,
  patchState
};
