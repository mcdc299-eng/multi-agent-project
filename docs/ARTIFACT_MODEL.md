# Artifact Model

## Decision record artifact (Slice 8)

Completing a run via **`POST /runs/{id}/complete`** always creates an artifact of type **`decision_record`** whose Markdown body mirrors the persisted **decision_records** row (compressed outcome type, reason, confidence, next action, optional fields). Listing decision records: **`GET /runs/{id}/decision-records`**.

## Artifact types

The execution console should produce consistent artifact types:

- `decision_record`
- `implementation_prompt`
- `architecture_spec`
- `critique_report`
- `research_brief`
- `markdown_export`
- `json_export`
- `provider_comparison`
- `synthesis_summary`

Each artifact should have a run id, timestamp, run type, and source inputs for traceability.
