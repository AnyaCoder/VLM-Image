"use strict";

const { obj, pickPayload, s, uniqIntegers } = require("./utils");

function hasOwn(value, key) {
  return Object.prototype.hasOwnProperty.call(obj(value), key);
}

function readLegacyNextAction(value) {
  return obj(obj(value).next_action);
}

function readLegacyToolName(value) {
  const source = obj(value);
  const toolName = s(source.tool_name);

  if (toolName) {
    return toolName;
  }

  return s(readLegacyNextAction(source).tool_name);
}

function readLegacyToolArgs(value) {
  const source = obj(value);

  if (hasOwn(source, "tool_args")) {
    return obj(source.tool_args);
  }

  return obj(readLegacyNextAction(source).tool_args);
}

function readLegacyDirectAnswer(value) {
  const source = obj(value);
  const directAnswer = s(source.direct_answer);

  if (directAnswer) {
    return directAnswer;
  }

  return s(obj(readLegacyToolArgs(source).skip_result).answer);
}

function createEmptyProposal() {
  return {
    source: "",
    thought: "",
    selected_option_code: "",
    decision: "",
    direct_answer: "",
    tool_name: "",
    tool_args: {},
    consumes_step_ids: [],
    blocked_reason: ""
  };
}

function normalizeProposal(value) {
  const source = obj(value);

  return {
    source: s(source.source),
    thought: s(source.thought),
    selected_option_code: s(source.selected_option_code),
    decision: s(source.decision),
    direct_answer: readLegacyDirectAnswer(source),
    tool_name: readLegacyToolName(source),
    tool_args: readLegacyToolArgs(source),
    consumes_step_ids: uniqIntegers(source.consumes_step_ids),
    blocked_reason: s(source.blocked_reason)
  };
}

function readProposalPayload(payload, source) {
  return {
    ...normalizeProposal(pickPayload(payload)),
    source: s(source)
  };
}

module.exports = {
  createEmptyProposal,
  normalizeProposal,
  readProposalPayload
};
