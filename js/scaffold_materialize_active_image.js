const { normalizeScaffoldState } = require("n8n-runner-foundation");

const item = $input.first();
const state = normalizeScaffoldState(item.json);
const binary = item.binary ?? {};
const requestImage = state.request.image;
const imageContext = state.runtime.image_context;

const shouldMaterializeRequestImage =
  imageContext.source === "request_image" &&
  !imageContext.data_url &&
  requestImage.has_image === true &&
  requestImage.binary_key;

return (async () => {
  if (!shouldMaterializeRequestImage) {
    return [
      {
        json: state,
        binary
      }
    ];
  }

  const binaryKey = String(requestImage.binary_key);
  const buffer = await helpers.getBinaryDataBuffer(0, binaryKey);
  const mimeType =
    (typeof requestImage.mime_type === "string" && requestImage.mime_type.trim()) ||
    (binary[binaryKey] || {}).mimeType ||
    "image/png";
  const dataUrl = `data:${mimeType};base64,${buffer.toString("base64")}`;
  const imageName =
    (typeof requestImage.name === "string" && requestImage.name.trim()) ||
    imageContext.name ||
    "input-image.png";

  return [
    {
      json: {
        ...state,
        request: {
          ...state.request,
          image: {
            ...requestImage,
            data_url: dataUrl
          }
        },
        runtime: {
          ...state.runtime,
          image_context: {
            ...imageContext,
            data_url: dataUrl,
            name: imageName
          }
        }
      },
      binary
    }
  ];
})();
