# Product Spec - Multi-Agent Execution Console

## Purpose

Build an execution-oriented AI console that turns rough asks into high-quality prompts, runs structured AI workflows, and produces implementation-ready handoff outputs.

## Non-Negotiable Principles

1. The system is not a generic multi-chat wrapper.
2. Every run must compress uncertainty into one of: decision, implementation task, experiment, artifact, behavior change, or deliberate defer-with-reason.
3. Prompt quality is part of the product, not an optional feature.
4. More model outputs are only useful if the system compares, critiques, and synthesizes them.
5. Disagreement between models must be surfaced, not hidden.
6. Every implementation task must include scope, acceptance criteria, verifier commands, and stop conditions.
7. The system must distinguish chat providers, research providers, implementation targets, and local/private models.
8. Phone access must support quick capture, not only desktop-style interaction.
9. Sensitive content must be classified before being sent to external providers.
10. The MVP succeeds only if it helps complete a real implementation task faster than the current workflow.

## Run completion (Slice 8)

- Each run has **`completion_status`**: `open`, `completed`, or `deferred`.
- Operators close the loop with **`POST /runs/{id}/complete`**, choosing one **`compressed_output_type`**: `decision`, `implementation_task`, `experiment`, `artifact`, `behavior_change`, or `defer_with_reason`.
- **`defer_with_reason`** sets **`deferred`** explicitly; other types set **`completed`**.
- **`GET /runs/{id}/review`** summarizes what is missing and recommends a completion type without calling providers.

## Initial Product Outcome

This first slice establishes documentation and a minimal backend that can:

- reframe rough asks into structured execution prompts
- generate implementation handoff prompts for coding tools
