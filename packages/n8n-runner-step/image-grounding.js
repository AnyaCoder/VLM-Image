"use strict";

const { arr, obj, s, stepId, uniqIntegers } = require("../n8n-runner-foundation");

function buildVisibleImageConsumes(semantics, imageContext) {
  return uniqIntegers([
    ...arr(semantics.refs),
    stepId(obj(imageContext).source_step_id)
  ]);
}

function buildVisibleImageAnswerOption(semantics, imageContext) {
  return {
    code: "ANSWER_VISIBLE_IMAGE",
    decision: "skip",
    consumes_step_ids: buildVisibleImageConsumes(semantics, imageContext),
    blocked_reason: "",
    note: "Directly answer from the currently visible image.",
    answer_field: "direct_answer",
    tool_name: "",
    tool_args: {}
  };
}

function buildImageInspectionGrounding(semantics, imageContext) {
  if (s(semantics.kind) !== "image_inspection") {
    return null;
  }

  if (!s(obj(imageContext).data_url)) {
    return {
      mode: "image_inspection",
      allowed_decisions: ["blocked"],
      options: []
    };
  }

  return {
    mode: "image_inspection",
    allowed_decisions: ["skip"],
    options: [buildVisibleImageAnswerOption(semantics, imageContext)]
  };
}

module.exports = {
  buildImageInspectionGrounding
};
