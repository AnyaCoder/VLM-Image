"use strict";

const { DEFAULT_IMAGE_NAME } = require("./constants");
const { arr, obj, s } = require("./utils");

function buildImageRequest(binaryData, imageFile, imageBuffer) {
  if (!imageFile) {
    return {
      has_image: false,
      image_binary_key: "",
      image_data_url: "",
      image_name: DEFAULT_IMAGE_NAME,
      mime_type: ""
    };
  }

  const binaryEntry = obj(obj(binaryData)[imageFile.binary_key]);
  const mimeType = s(binaryEntry.mimeType) || s(imageFile.mime_type) || "image/png";
  const dataUrl = Buffer.isBuffer(imageBuffer)
    ? `data:${mimeType};base64,${imageBuffer.toString("base64")}`
    : "";

  return {
    has_image: true,
    image_binary_key: s(imageFile.binary_key),
    image_data_url: dataUrl,
    image_name: s(imageFile.image_name, DEFAULT_IMAGE_NAME),
    mime_type: mimeType
  };
}

function selectInputImage(files) {
  const image = arr(files).find((file) => obj(file).fileType === "image");

  if (!image || !s(image.binaryKey)) {
    return null;
  }

  return {
    binary_key: s(image.binaryKey),
    image_name: s(image.fileName) || s(image.name) || DEFAULT_IMAGE_NAME,
    mime_type: s(image.mimeType)
  };
}

module.exports = {
  buildImageRequest,
  selectInputImage
};
