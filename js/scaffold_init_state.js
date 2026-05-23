const {
  buildImageRequest,
  createScaffoldState,
  selectInputImage
} = require("n8n-runner-foundation");
const { createToolCatalog } = require("n8n-runner-tools");

function readChatInput(payload) {
  const source =
    payload && typeof payload === "object" && !Array.isArray(payload) ? payload : {};
  const nested =
    source.data && typeof source.data === "object" && !Array.isArray(source.data)
      ? source.data
      : {};
  const candidates = [
    source.chatInput,
    source["data[chatInput]"],
    nested.chatInput,
    source.text,
    source["data[text]"]
  ];

  for (const candidate of candidates) {
    if (typeof candidate !== "string") {
      continue;
    }

    const value = candidate.trim();

    if (value) {
      return value;
    }
  }

  return "";
}

const item = $input.first();
const triggerItem = $("When chat message received").first();
const imageFile = selectInputImage(triggerItem.json.files);
const imageRequest = buildImageRequest(item.binary ?? {}, imageFile, null);

return [
  {
    json: createScaffoldState({
      text: readChatInput(triggerItem.json),
      has_image: imageRequest.has_image,
      image_binary_key: imageRequest.image_binary_key,
      image_data_url: imageRequest.image_data_url,
      image_name: imageRequest.image_name,
      image_mime_type: imageRequest.mime_type,
      tools: createToolCatalog(),
      max_steps: 8,
      max_replans: 2
    }),
    binary: item.binary ?? {}
  }
];
