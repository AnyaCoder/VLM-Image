"use strict";

const {
  PLANNING_STATUS_ACCEPTED,
  PLANNING_STATUS_BLOCKED,
  PLANNING_STATUS_NEEDS_REPLAN
} = require("../n8n-runner-foundation");
const { normalizeScaffoldState, patchState, arr, obj, pickPayload, s } =
  require("../n8n-runner-foundation");
const { parseStepSemantics } = require("../n8n-runner-step");
const { parsePlanStep } = require("../n8n-runner-tools");

function createPlanReview(issue, reviewable) {
  return {
    issue,
    reviewable
  };
}

function findPlanIssueDetail(steps) {
  const normalizedSteps = arr(steps).map((value) => s(String(value))).filter(Boolean);

  if (normalizedSteps.length === 0) {
    return createPlanReview("Plan must contain at least one step.", false);
  }

  for (let index = 0; index < normalizedSteps.length; index += 1) {
    const parsed = parsePlanStep(normalizedSteps[index]);

    if (!parsed.ok) {
      return createPlanReview(
        `Plan step must match "Step N. ..." format: ${normalizedSteps[index]}`,
        false
      );
    }

    if (parsed.step_number !== index + 1) {
      return createPlanReview(
        `Plan step numbering must be continuous. Expected Step ${index + 1}.`,
        false
      );
    }

    if (!parsed.body) {
      return createPlanReview(`Step ${index + 1} must not be empty.`, false);
    }

    const semantics = parseStepSemantics(normalizedSteps[index]);

    if (semantics.kind === "arithmetic" && !obj(semantics.arithmetic).ok) {
      return createPlanReview(
        `Step ${index + 1} must express one grounded arithmetic operation.`,
        true
      );
    }
  }

  return createPlanReview("", false);
}

function findPlanIssue(steps) {
  return findPlanIssueDetail(steps).issue;
}

function acceptPlanForReflection(current, steps, source, issue) {
  return patchState(current, {
    agent: {
      plan: {
        steps,
        current: "",
        completed: []
      },
      flags: {
        needs_replan: false
      },
      memory: {
        replan_reason: issue,
        last_error: ""
      }
    },
    runtime: {
      planning: {
        status: PLANNING_STATUS_ACCEPTED,
        reason: issue,
        note: s(source.planner_note)
      },
      reflection: {
        note: s(source.planner_note),
        mode: "draft_validation_issue"
      }
    }
  });
}

function applyPlannerOutput(state, payload) {
  const current = normalizeScaffoldState(state);
  const source = pickPayload(payload);
  const steps = arr(source.proposed_plan).map((value) => s(String(value))).filter(Boolean);
  const issueDetail = findPlanIssueDetail(steps);
  const issue = issueDetail.issue;

  if (issue && issueDetail.reviewable) {
    return acceptPlanForReflection(current, steps, source, issue);
  }

  if (issue) {
    const replanCount = current.agent.flags.replan_count + 1;
    const reachedLimit = replanCount > current.scaffold.planner.max_replans;

    return patchState(current, {
      agent: {
        flags: {
          needs_replan: !reachedLimit,
          replan_count: replanCount
        },
        memory: {
          last_error: reachedLimit ? issue : "",
          replan_reason: issue
        }
      },
      runtime: {
        planning: {
          status: reachedLimit ? PLANNING_STATUS_BLOCKED : PLANNING_STATUS_NEEDS_REPLAN,
          reason: issue,
          note: s(source.planner_note)
        },
        reflection: {
          note: s(source.planner_note)
        }
      }
    });
  }

  return patchState(current, {
    agent: {
      plan: {
        steps,
        current: "",
        completed: []
      },
      flags: {
        needs_replan: false,
        replan_count: 0
      },
      memory: {
        replan_reason: "",
        last_error: ""
      }
    },
    runtime: {
      planning: {
        status: PLANNING_STATUS_ACCEPTED,
        reason: "",
        note: s(source.planner_note)
      },
      reflection: {
        note: s(source.planner_note),
        mode: ""
      }
    }
  });
}

module.exports = {
  applyPlannerOutput,
  findPlanIssueDetail,
  findPlanIssue
};
