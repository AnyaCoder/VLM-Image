"use strict";

function s(value, fallback) {
  if (typeof value === "string" && value.trim()) {
    return value.trim();
  }

  return typeof fallback === "string" ? fallback : "";
}

function n(value, fallback) {
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

function arr(value) {
  return Array.isArray(value) ? value : [];
}

function obj(value) {
  return value && typeof value === "object" && !Array.isArray(value) ? value : {};
}

function pickPayload(value) {
  const source = obj(value);
  return source.output && typeof source.output === "object" && !Array.isArray(source.output)
    ? obj(source.output)
    : source;
}

function clone(value) {
  if (value === undefined) {
    return undefined;
  }

  return JSON.parse(JSON.stringify(value));
}

function mergeDeep(base, patch) {
  if (Array.isArray(patch)) {
    return patch.slice();
  }

  if (!patch || typeof patch !== "object") {
    return patch;
  }

  const left = obj(base);
  const merged = { ...left };

  for (const [key, value] of Object.entries(patch)) {
    const leftValue = left[key];
    const bothObjects =
      value &&
      typeof value === "object" &&
      !Array.isArray(value) &&
      leftValue &&
      typeof leftValue === "object" &&
      !Array.isArray(leftValue);

    merged[key] = bothObjects ? mergeDeep(leftValue, value) : clone(value);
  }

  return merged;
}

function stepId(value) {
  const number = Number(value);
  return Number.isInteger(number) && number > 0 ? number : 0;
}

function uniqStrings(values) {
  return [
    ...new Set(
      arr(values)
        .map((value) => {
          if (typeof value === "string") {
            return s(value);
          }

          if (value === null || value === undefined) {
            return "";
          }

          return s(String(value));
        })
        .filter(Boolean)
    )
  ];
}

function uniqIntegers(values) {
  return [...new Set(arr(values).map((value) => stepId(value)).filter(Boolean))];
}

function parseDataUrl(value, fieldName) {
  const source = s(value);
  const match = /^data:([^;]+);base64,(.+)$/s.exec(source);

  if (!match) {
    throw new Error(`${fieldName} must be a valid data URL`);
  }

  return {
    data_url: source,
    mime_type: match[1],
    buffer: Buffer.from(match[2], "base64")
  };
}

module.exports = {
  arr,
  clone,
  mergeDeep,
  n,
  obj,
  parseDataUrl,
  pickPayload,
  s,
  stepId,
  uniqIntegers,
  uniqStrings
};
