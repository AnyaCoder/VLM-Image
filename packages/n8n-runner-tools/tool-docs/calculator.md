# calculator

## Purpose

Execute exactly one grounded arithmetic operation and return one numeric result.

## Use When

- The current step needs one arithmetic operation.
- The operands are already available as concrete literals or grounded step results.
- The operation is exactly one of: identity, add, subtract, multiply, divide.

## Do Not Use When

- The step requires multiple arithmetic operations in one tool call.
- The operands are unresolved expressions.
- The required value has not been produced yet by a previous grounded step.
- The step is about inspecting an image or transforming image pixels.

## Required Inputs

- `operation`: one of `identity`, `add`, `subtract`, `multiply`, `divide`
- `a`: concrete number
- `b`: concrete number for binary operations

## Output

- A single numeric result in `result`

## Tool Definition

```json
{
  "type": "function",
  "name": "calculator",
  "description": "Performs exactly one arithmetic operation. Supports one unary operation: identity. Supports binary operations: add, subtract, multiply, divide. Use identity only to return a single already-known numeric value as-is. Do not pass compound expressions. For multi-step arithmetic, call this tool repeatedly. Arguments must be concrete numeric values. Never pass unresolved expressions such as 647 * 198, 56 / 14, x + y, or previous_result.",
  "parameters": {
    "type": "object",
    "additionalProperties": false,
    "required": ["operation", "a"],
    "properties": {
      "operation": {
        "type": "string",
        "enum": ["identity", "add", "subtract", "multiply", "divide"]
      },
      "a": { "type": "number" },
      "b": { "type": "number" }
    }
  }
}
```
