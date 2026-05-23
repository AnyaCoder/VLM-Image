"use strict";

const {
  DEFAULT_IMAGE_NAME,
  obj,
  parseDataUrl,
  s,
  stepId
} = require("../../n8n-runner-foundation");
const { extractImagePayload, findUnconsumedResult } = require("../tool-helpers");

function matchesCropStep(stepBody) {
  return /裁剪|crop|区域|局部|放大|zoom|x1|y1|x2|y2/i.test(s(stepBody));
}

function resolveCropSource(state, actionInput) {
  const imageSource = s(actionInput.image_source);

  if (imageSource === "request_image") {
    return parseDataUrl(state.request.image.data_url, "request.image.data_url");
  }

  if (imageSource === "step_result") {
    const result = findUnconsumedResult(state, actionInput.source_step_id);

    if (!result) {
      throw new Error(`Missing step_result source_step_id: ${actionInput.source_step_id}`);
    }

    const image = extractImagePayload(result.value);

    if (!image) {
      throw new Error(`Step ${actionInput.source_step_id} does not contain an image result`);
    }

    return image;
  }

  throw new Error(`Unsupported image_source: ${imageSource}`);
}

function clampCropBounds(width, height, input) {
  const x1 = Math.floor(Math.min(Number(input.x1), Number(input.x2)));
  const y1 = Math.floor(Math.min(Number(input.y1), Number(input.y2)));
  const x2 = Math.ceil(Math.max(Number(input.x1), Number(input.x2)));
  const y2 = Math.ceil(Math.max(Number(input.y1), Number(input.y2)));
  const left = Math.max(0, Math.min(width, x1));
  const top = Math.max(0, Math.min(height, y1));
  const right = Math.max(0, Math.min(width, x2));
  const bottom = Math.max(0, Math.min(height, y2));

  if (right <= left || bottom <= top) {
    throw new Error("Crop bounds are empty after clamping");
  }

  return {
    x: left,
    y: top,
    width: right - left,
    height: bottom - top
  };
}

async function runCropImage(state, actionInput) {
  const jimpModule = require("jimp");
  const Jimp = jimpModule.Jimp || jimpModule;
  const source = resolveCropSource(state, actionInput);
  const image = await Jimp.read(source.buffer);
  const bounds = clampCropBounds(image.bitmap.width, image.bitmap.height, actionInput);
  const cropped = image.clone().crop(bounds.x, bounds.y, bounds.width, bounds.height);
  const outputBuffer = await cropped.getBuffer("image/png");
  const dataUrl = `data:image/png;base64,${outputBuffer.toString("base64")}`;

  return {
    image: {
      data_url: dataUrl,
      name: DEFAULT_IMAGE_NAME
    }
  };
}

function extractValue(toolOutput) {
  const output = obj(toolOutput);

  if (obj(output.image).data_url) {
    return {
      image: obj(output.image)
    };
  }

  return toolOutput ?? null;
}

module.exports = {
  name: "crop_image",
  kind: "image_crop",
  priority: 20,
  definition: {
    type: "function",
    name: "crop_image",
    description: "Crop one rectangular region from the current image.",
    parameters: {
      type: "object",
      additionalProperties: false,
      required: ["image_source", "x1", "y1", "x2", "y2"],
      properties: {
        image_source: {
          type: "string",
          enum: ["request_image", "step_result"]
        },
        source_step_id: { type: "integer" },
        x1: { type: "number" },
        y1: { type: "number" },
        x2: { type: "number" },
        y2: { type: "number" }
      }
    }
  },
  matchesStep(semantics) {
    return matchesCropStep(semantics.step_body);
  },
  execute({ state, actionInput }) {
    return runCropImage(state, actionInput);
  },
  extractValue,
  matchesCropStep
};
