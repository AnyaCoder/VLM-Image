"use strict";

const {
  PLAN_STEP_PATTERN,
  arr,
  s,
  stepId,
  uniqIntegers
} = require("../n8n-runner-foundation");

function parsePlanStep(stepText) {
  const match = PLAN_STEP_PATTERN.exec(s(stepText));

  if (!match) {
    return {
      ok: false,
      step_number: 0,
      body: ""
    };
  }

  return {
    ok: true,
    step_number: Number(match[1]),
    body: s(match[2])
  };
}

function parseStepReferences(stepBody) {
  return uniqIntegers(
    [...s(stepBody).matchAll(/Step\s+(\d+)(?:\s*的结果)?/gi)].map((match) => match[1])
  );
}

function parseStepLiterals(stepBody) {
  return arr(s(stepBody).match(/[+-]?\d+(?:\.\d+)?/g))
    .map((value) => Number(value))
    .filter(Number.isFinite);
}

function parseBaseStepSemantics(stepText) {
  const parsed = parsePlanStep(stepText);

  if (!parsed.ok) {
    return {
      step_id: 0,
      step_text: s(stepText),
      step_body: "",
      kind: "generic",
      refs: [],
      literals: [],
      arithmetic: {},
      preferred_tools: []
    };
  }

  return {
    step_id: parsed.step_number,
    step_text: s(stepText),
    step_body: parsed.body,
    kind: "generic",
    refs: parseStepReferences(parsed.body),
    literals: parseStepLiterals(parsed.body),
    arithmetic: {},
    preferred_tools: []
  };
}

function normalizeArithmeticText(stepBody) {
  const text = s(stepBody)
    .replace(/^计算\s*/i, "")
    .replace(/Step\s+(\d+)\s*的结果/gi, "@$1")
    .replace(/Step\s+(\d+)/gi, "@$1");
  const natural = /^(?:将|把)?\s*(.+?)\s*(?:与|和)\s*(.+?)\s*相([加减乘除])$/i.exec(text);

  if (natural) {
    const operation = { 加: "+", 减: "-", 乘: "*", 除: "/" }[natural[3]];
    return `${s(natural[1])} ${operation} ${s(natural[2])}`;
  }

  return text
    .replace(/加/g, "+")
    .replace(/减/g, "-")
    .replace(/乘/g, "*")
    .replace(/除/g, "/");
}

function tokenizeArithmetic(stepBody) {
  const source = normalizeArithmeticText(stepBody);
  const tokens = [];
  let index = 0;

  while (index < source.length) {
    const char = source[index];

    if (/\s/.test(char)) {
      index += 1;
      continue;
    }

    if (char === "@") {
      const match = /^@(\d+)/.exec(source.slice(index));

      if (!match) {
        return { ok: false, tokens: [] };
      }

      tokens.push({ type: "step", value: stepId(match[1]) });
      index += match[0].length;
      continue;
    }

    if (/[0-9.]/.test(char)) {
      const match = /^\d+(?:\.\d+)?/.exec(source.slice(index));

      if (!match) {
        return { ok: false, tokens: [] };
      }

      tokens.push({ type: "number", value: Number(match[0]) });
      index += match[0].length;
      continue;
    }

    if ("+-*/()".includes(char)) {
      tokens.push({ type: char });
      index += 1;
      continue;
    }

    return { ok: false, tokens: [] };
  }

  return { ok: tokens.length > 0, tokens };
}

function parseArithmeticTokens(tokens) {
  let index = 0;

  function peek() {
    return tokens[index] || null;
  }

  function consume() {
    const token = tokens[index] || null;

    if (token) {
      index += 1;
    }

    return token;
  }

  function parsePrimary() {
    const token = consume();

    if (!token) {
      return null;
    }

    if (token.type === "number") {
      return { kind: "literal", value: token.value };
    }

    if (token.type === "step") {
      return { kind: "step_result", step_id: token.value };
    }

    if (token.type === "(") {
      const nested = parseExpression();
      const closing = consume();
      return closing && closing.type === ")" ? nested : null;
    }

    return null;
  }

  function parseTerm() {
    let left = parsePrimary();

    while (left && peek() && (peek().type === "*" || peek().type === "/")) {
      const operator = consume().type;
      const right = parsePrimary();

      if (!right) {
        return null;
      }

      left = { kind: "binary", operation: operator, left, right };
    }

    return left;
  }

  function parseExpression() {
    let left = parseTerm();

    while (left && peek() && (peek().type === "+" || peek().type === "-")) {
      const operator = consume().type;
      const right = parseTerm();

      if (!right) {
        return null;
      }

      left = { kind: "binary", operation: operator, left, right };
    }

    return left;
  }

  const ast = parseExpression();
  return ast && index === tokens.length ? ast : null;
}

function normalizeArithmeticLeaf(node) {
  if (!node || typeof node !== "object") {
    return null;
  }

  if (node.kind === "literal" || node.kind === "step_result") {
    return node;
  }

  return null;
}

function parseArithmeticStep(stepBody) {
  const tokenized = tokenizeArithmetic(stepBody);

  if (!tokenized.ok) {
    return { ok: false, operation: "", left: {}, right: {} };
  }

  const ast = parseArithmeticTokens(tokenized.tokens);

  if (!ast) {
    return { ok: false, operation: "", left: {}, right: {} };
  }

  if (ast.kind === "literal" || ast.kind === "step_result") {
    const operand = normalizeArithmeticLeaf(ast);

    if (!operand) {
      return { ok: false, operation: "", left: {}, right: {} };
    }

    return {
      ok: true,
      operation: "identity",
      left: operand,
      right: {}
    };
  }

  if (ast.kind !== "binary") {
    return { ok: false, operation: "", left: {}, right: {} };
  }

  const left = normalizeArithmeticLeaf(ast.left);
  const right = normalizeArithmeticLeaf(ast.right);

  if (!left || !right) {
    return { ok: false, operation: "", left: {}, right: {} };
  }

  return {
    ok: true,
    operation: ast.operation,
    left,
    right
  };
}

function matchesArithmeticStep(stepBody) {
  return /计算|求值|[+\-*/()]|加|减|乘|除/i.test(s(stepBody));
}

function matchesImageInspectionStep(stepBody) {
  return /描述|识别|读取|观察|查看|统计|数一数|inspect|describe|identify|read|count/i.test(
    s(stepBody)
  );
}

module.exports = {
  matchesArithmeticStep,
  matchesImageInspectionStep,
  parseArithmeticStep,
  parseBaseStepSemantics,
  parsePlanStep
};
