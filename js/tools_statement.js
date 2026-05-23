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

const input = $input.first();

return [
  {
    json: {
      chatInput: readChatInput(input.json),
      tools: createToolCatalog()
    },
    binary: input.binary ?? {}
  }
];
