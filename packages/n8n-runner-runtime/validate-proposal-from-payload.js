"use strict";

const { buildEnabledToolNameSet } = require("../n8n-runner-step");
const { createEmptyProposal, readProposalPayload, normalizeScaffoldState, patchState, arr, obj, s, uniqIntegers } =
  require("../n8n-runner-foundation");
const { findToolAdapter } = require("../n8n-runner-tools");

function validationAccepted(decision, consumes) {
  return {
    status: "accepted",
    reason: "",
    repair_hint: "",
    expected_consumes_step_ids: uniqIntegers(consumes),
    normalized_decision: decision
  };
}

function validationBlocked(reason) {
  return {
    status: "blocked",
    reason: s(reason),
    repair_hint: "",
    expected_consumes_step_ids: [],
    normalized_decision: {
      type: "blocked",
      action: "",
      action_input: {},
      blocked_reason: s(reason)
    }
  };
}

function validationRepairable(reason, repairHint) {
  return {
    status: "repairable",
    reason: s(reason),
    repair_hint: s(repairHint),
    expected_consumes_step_ids: [],
    normalized_decision: {}
  };
}

function setProposalAndValidation(state, proposal, validation) {
  return patchState(state, {
    scaffold: {
      proposal: {
        ...createEmptyProposal(),
        ...proposal
      },
      validation
    },
    runtime: {
      decision: obj(validation.normalized_decision)
    }
  });
}

function buildSkipDecision(answer) {
  return {
    type: "skip",
    action: "",
    action_input: {
      skip_result: {
        answer
      }
    },
    blocked_reason: ""
  };
}

function buildCallToolDecision(toolName, toolArgs) {
  return {
    type: "call_tool",
    action: toolName,
    action_input: toolArgs,
    blocked_reason: ""
  };
}

function validateToolName(state, toolName) {
  const normalizedName = s(toolName);

  if (!normalizedName) {
    return {
      ok: false,
      reason: "call_tool requires tool_name",
      repair_hint: "Return one supported tool name."
    };
  }

  const enabledToolNames = buildEnabledToolNameSet(state);

  if (enabledToolNames && !enabledToolNames.has(normalizedName)) {
    return {
      ok: false,
      reason: `Unsupported tool: ${normalizedName}`,
      repair_hint: "Choose one tool from the provided tool catalog."
    };
  }

  if (!findToolAdapter(normalizedName)) {
    return {
      ok: false,
      reason: `Tool is not executable: ${normalizedName}`,
      repair_hint: "Choose one tool that exists in the runner tool registry."
    };
  }

  return {
    ok: true,
    reason: "",
    repair_hint: ""
  };
}

function normalizeOption(value) {
  const source = obj(value);

  return {
    code: s(source.code),
    decision: s(source.decision),
    direct_answer: s(source.direct_answer),
    tool_name: s(source.tool_name),
    tool_args: obj(source.tool_args),
    consumes_step_ids: uniqIntegers(source.consumes_step_ids),
    blocked_reason: s(source.blocked_reason)
  };
}

function bindProposalToOption(proposal, option) {
  return {
    ...proposal,
    selected_option_code: option.code,
    decision: option.decision,
    tool_name: option.tool_name,
    tool_args: option.tool_args,
    consumes_step_ids: option.consumes_step_ids,
    blocked_reason: option.blocked_reason
  };
}

function validateSelectedOption(current, proposal) {
  const options = arr(current.runtime.action_grounding.options).map(normalizeOption);
  const selected = options.find((option) => option.code === proposal.selected_option_code);

  if (!selected) {
    return setProposalAndValidation(
      current,
      {
        ...proposal,
        decision: "",
        tool_name: "",
        tool_args: {},
        consumes_step_ids: [],
        blocked_reason: ""
      },
      validationRepairable(
        `Unknown selected_option_code: ${proposal.selected_option_code}`,
        "Select one of the provided grounded options."
      )
    );
  }

  const boundProposal = bindProposalToOption(proposal, selected);

  if (selected.decision === "skip") {
    if (!proposal.direct_answer) {
      return setProposalAndValidation(
        current,
        boundProposal,
        validationRepairable(
          "Selected direct-answer option requires direct_answer.",
          "Keep the selected option and place the grounded answer in direct_answer."
        )
      );
    }

    return setProposalAndValidation(
      current,
      {
        ...boundProposal,
        direct_answer: proposal.direct_answer
      },
      validationAccepted(buildSkipDecision(proposal.direct_answer), selected.consumes_step_ids)
    );
  }

  if (selected.decision === "call_tool") {
    return setProposalAndValidation(
      current,
      boundProposal,
      validationAccepted(
        buildCallToolDecision(selected.tool_name, selected.tool_args),
        selected.consumes_step_ids
      )
    );
  }

  return setProposalAndValidation(
    current,
    boundProposal,
    validationBlocked(selected.blocked_reason || "Current step is blocked.")
  );
}

function validateFreeProposal(current, proposal) {
  if (proposal.decision === "blocked") {
    return setProposalAndValidation(
      current,
      proposal,
      validationBlocked(proposal.blocked_reason || "Current step is blocked.")
    );
  }

  if (proposal.decision === "skip") {
    if (!proposal.direct_answer) {
      return setProposalAndValidation(
        current,
        proposal,
        validationRepairable("skip requires direct_answer", "Return a grounded direct_answer.")
      );
    }

    return setProposalAndValidation(
      current,
      {
        ...proposal,
        tool_name: "",
        tool_args: {},
        blocked_reason: ""
      },
      validationAccepted(buildSkipDecision(proposal.direct_answer), proposal.consumes_step_ids)
    );
  }

  if (proposal.decision === "call_tool") {
    const toolValidation = validateToolName(current, proposal.tool_name);

    if (!toolValidation.ok) {
      return setProposalAndValidation(
        current,
        proposal,
        validationRepairable(toolValidation.reason, toolValidation.repair_hint)
      );
    }

    return setProposalAndValidation(
      current,
      proposal,
      validationAccepted(
        buildCallToolDecision(proposal.tool_name, proposal.tool_args),
        proposal.consumes_step_ids
      )
    );
  }

  return setProposalAndValidation(
    current,
    proposal,
    validationRepairable("Proposal is incomplete.", "Return one complete single-step action.")
  );
}

function validateProposalFromPayload(state, payload, source) {
  const current = normalizeScaffoldState(state);
  const proposal = readProposalPayload(payload, source);
  const options = arr(current.runtime.action_grounding.options);

  if (options.length > 0 && !proposal.selected_option_code) {
    return setProposalAndValidation(
      current,
      proposal,
      validationRepairable(
        "This step has grounded options and must use selected_option_code.",
        "Choose exactly one provided grounded option."
      )
    );
  }

  if (proposal.selected_option_code) {
    return validateSelectedOption(current, proposal);
  }

  return validateFreeProposal(current, proposal);
}

module.exports = {
  validateProposalFromPayload
};
