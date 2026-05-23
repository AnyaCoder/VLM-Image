"use strict";

const { parseArithmeticStep, matchesArithmeticStep } = require("../step-language");
const { resolveNumericStepResult } = require("../tool-helpers");
const { obj, s } = require("../../n8n-runner-foundation");

function normalizeOperation(value) {
  return {
    "+": "add",
    "-": "subtract",
    "*": "multiply",
    "/": "divide",
    add: "add",
    subtract: "subtract",
    multiply: "multiply",
    divide: "divide",
    identity: "identity"
  }[s(value)];
}

function resolveOperand(state, operand) {
  if (operand.kind === "literal") {
    return {
      ok: true,
      value: operand.value
    };
  }

  if (operand.kind !== "step_result") {
    return {
      ok: false,
      reason: "Current arithmetic step is not grounded."
    };
  }

  return resolveNumericStepResult(state, operand.step_id);
}

function buildGrounding({ state, semantics }) {
  const arithmetic = obj(semantics.arithmetic);

  if (!arithmetic.ok) {
    return {
      mode: "arithmetic",
      allowed_decisions: ["blocked"],
      options: []
    };
  }

  const left = resolveOperand(state, arithmetic.left);
  const operation = normalizeOperation(arithmetic.operation);
  const isIdentity = operation === "identity";
  const right = isIdentity ? { ok: true, value: null } : resolveOperand(state, arithmetic.right);

  if (!left.ok || !right.ok) {
    return {
      mode: "arithmetic",
      allowed_decisions: ["blocked"],
      options: []
    };
  }

  return {
    mode: "arithmetic",
    allowed_decisions: ["call_tool"],
    options: [
      {
        code: "CALL_CALCULATOR",
        decision: "call_tool",
        consumes_step_ids: semantics.refs,
        blocked_reason: "",
        tool_name: "calculator",
        tool_args: isIdentity
          ? {
              operation: "identity",
              a: left.value
            }
          : {
              operation,
              a: left.value,
              b: right.value
            }
      }
    ]
  };
}

function runCalculator(input) {
  const operation = normalizeOperation(input.operation);
  const a = Number(input.a);
  const b = Number(input.b);

  if (!Number.isFinite(a)) {
    throw new Error("calculator.a must be a finite number");
  }

  if (operation === "identity") {
    return { result: a };
  }

  if (!Number.isFinite(b)) {
    throw new Error("calculator.b must be a finite number");
  }

  if (operation === "add") {
    return { result: a + b };
  }

  if (operation === "subtract") {
    return { result: a - b };
  }

  if (operation === "multiply") {
    return { result: a * b };
  }

  if (operation === "divide") {
    if (b === 0) {
      throw new Error("calculator.b cannot be 0 when operation is divide");
    }

    return { result: a / b };
  }

  throw new Error(`Unsupported calculator operation: ${s(input.operation)}`);
}

function extractValue(toolOutput) {
  const output = obj(toolOutput);

  if (typeof output.result === "number") {
    return output.result;
  }

  if (typeof output.result === "string") {
    return output.result;
  }

  return toolOutput ?? null;
}

module.exports = {
  name: "calculator",
  kind: "arithmetic",
  priority: 10,
  definition: {
    type: "function",
    name: "calculator",
    description: [
      "Performs exactly one arithmetic operation.",
      "Supports one unary operation: identity.",
      "Supports binary operations: add, subtract, multiply, divide.",
      "Use identity only to return a single already-known numeric value as-is.",
      "Do not pass compound expressions.",
      "For multi-step arithmetic, call this tool repeatedly.",
      "Arguments must be concrete numeric values.",
      "Never pass unresolved expressions such as 647 * 198, 56 / 14, x + y, or previous_result."
    ].join(" "),
    parameters: {
      type: "object",
      additionalProperties: false,
      required: ["operation", "a"],
      properties: {
        operation: {
          type: "string",
          enum: ["identity", "add", "subtract", "multiply", "divide"],
          description: "The single operation to perform."
        },
        a: {
          type: "number",
          description: "Primary operand, or the only operand for identity."
        },
        b: {
          type: "number",
          description: "Second operand for binary operations. Not needed if a is an operand for identity."
        }
      }
    },
    examples: [
      { when: "Need to materialize one known number.", input: { operation: "identity", a: 565 } },
      { when: "Need to compute one multiplication.", input: { operation: "multiply", a: 647, b: 198 } },
      { when: "Need to add two already-known intermediate results.", input: { operation: "add", a: 222822, b: 11 } }
    ]
  },
  matchesStep(semantics) {
    return matchesArithmeticStep(semantics.step_body);
  },
  enrichSemantics(semantics) {
    return {
      arithmetic: parseArithmeticStep(semantics.step_body)
    };
  },
  buildGrounding,
  execute({ actionInput }) {
    return runCalculator(actionInput);
  },
  extractValue,
  normalizeOperation
};
