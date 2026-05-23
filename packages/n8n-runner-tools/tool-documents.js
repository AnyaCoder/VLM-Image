"use strict";

const fs = require("node:fs");
const path = require("node:path");

const { clone, s } = require("../n8n-runner-foundation");

let cachedDocuments = null;

function readToolDocuments() {
  if (cachedDocuments) {
    return cachedDocuments.map((document) => clone(document));
  }

  const directory = path.join(__dirname, "tool-docs");
  const fileNames = fs
    .readdirSync(directory)
    .filter((fileName) => fileName.endsWith(".md"))
    .sort();

  cachedDocuments = fileNames.map((fileName) => {
    const toolName = s(path.basename(fileName, ".md"));
    const fullPath = path.join(directory, fileName);
    const text = fs.readFileSync(fullPath, "utf8");

    return {
      id: toolName,
      name: toolName,
      text,
      metadata: {
        tool_name: toolName,
        file_name: fileName
      }
    };
  });

  return cachedDocuments.map((document) => clone(document));
}

module.exports = {
  readToolDocuments
};
