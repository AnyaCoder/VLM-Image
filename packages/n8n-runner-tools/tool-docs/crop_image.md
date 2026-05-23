# crop_image

## Purpose

Crop one rectangular region from the current image and return a new image view.

## Use When

- The current step needs a closer or narrower image region.
- The target region can be specified with explicit pixel coordinates.
- The source image is either the original request image or an image produced by a previous step.

## Do Not Use When

- The task is only to describe or answer from the already visible image.
- The step needs semantic understanding without changing the image view.
- The required region coordinates are not grounded yet.
- The step is arithmetic or text-only transformation.

## Required Inputs

- `image_source`: `request_image` or `step_result`
- `source_step_id`: required when `image_source` is `step_result`
- `x1`, `y1`, `x2`, `y2`: numeric pixel coordinates

## Output

- A cropped PNG image in `image.data_url`

## Tool Definition

```json
{
  "type": "function",
  "name": "crop_image",
  "description": "Crop one rectangular region from the current image.",
  "parameters": {
    "type": "object",
    "additionalProperties": false,
    "required": ["image_source", "x1", "y1", "x2", "y2"],
    "properties": {
      "image_source": {
        "type": "string",
        "enum": ["request_image", "step_result"]
      },
      "source_step_id": { "type": "integer" },
      "x1": { "type": "number" },
      "y1": { "type": "number" },
      "x2": { "type": "number" },
      "y2": { "type": "number" }
    }
  }
}
```
