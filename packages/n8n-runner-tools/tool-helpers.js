"use strict";

const {
  DEFAULT_IMAGE_NAME,
  normalizeScaffoldState,
  obj,
  parseDataUrl,
  s,
  stepId
} = require("../n8n-runner-foundation");

function extractImagePayload(value) {
  const candidates = [obj(value), obj(obj(value).result), obj(obj(value).tool_output)];

  for (const candidate of candidates) {
    const image = obj(candidate.image);
    const nestedDataUrl = s(image.data_url);

    if (nestedDataUrl) {
      const parsed = parseDataUrl(nestedDataUrl, "image.data_url");

      return {
        data_url: parsed.data_url,
        mime_type: parsed.mime_type,
        buffer: parsed.buffer,
        image_name: s(image.name, DEFAULT_IMAGE_NAME)
      };
    }

    const directDataUrl = s(candidate.data_url);

    if (directDataUrl) {
      const parsed = parseDataUrl(directDataUrl, "data_url");

      return {
        data_url: parsed.data_url,
        mime_type: parsed.mime_type,
        buffer: parsed.buffer,
        image_name: s(candidate.source_image_name, DEFAULT_IMAGE_NAME)
      };
    }
  }

  return null;
}

function findUnconsumedResult(state, candidateStepId) {
  const current = normalizeScaffoldState(state);

  return (
    current.agent.results.unconsumed.find(
      (entry) => stepId(entry.step_id) === stepId(candidateStepId)
    ) || null
  );
}

function resolveNumericStepResult(state, candidateStepId) {
  const result = findUnconsumedResult(state, candidateStepId);

  if (!result || typeof result.value !== "number" || !Number.isFinite(result.value)) {
    return {
      ok: false,
      reason: `Missing grounded numeric result for Step ${candidateStepId}.`
    };
  }

  return {
    ok: true,
    value: result.value
  };
}

function resolveActiveImageContext(state, semantics) {
  const current = normalizeScaffoldState(state);

  for (const ref of semantics.refs) {
    const result = findUnconsumedResult(current, ref);

    if (!result) {
      continue;
    }

    const image = extractImagePayload(result.value);

    if (image) {
      return {
        data_url: image.data_url,
        name: image.image_name,
        source: "step_result",
        source_step_id: ref
      };
    }
  }

  if (current.request.image.has_image) {
    return {
      data_url: current.request.image.data_url,
      name: current.request.image.name,
      source: "request_image",
      source_step_id: 0
    };
  }

  return {
    data_url: "",
    name: DEFAULT_IMAGE_NAME,
    source: "",
    source_step_id: 0
  };
}

function extractFallbackToolValue(toolOutput) {
  const output = obj(toolOutput);

  if (typeof output.result === "number") {
    return output.result;
  }

  if (typeof output.result === "string") {
    return output.result;
  }

  if (obj(output.image).data_url) {
    return {
      image: obj(output.image)
    };
  }

  return toolOutput ?? null;
}

module.exports = {
  extractFallbackToolValue,
  extractImagePayload,
  findUnconsumedResult,
  resolveActiveImageContext,
  resolveNumericStepResult
};
