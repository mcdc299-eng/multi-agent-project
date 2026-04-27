# Security Notes

## Baseline Rules

- API keys stay server-side.
- Provider keys never go to the frontend.
- Do not expose publicly before auth/HTTPS/security review.
- Do not use browser automation.
- Do not use unofficial provider APIs.

## Sensitivity Levels

- `shareable`
- `project-related`
- `work-related`
- `private`
- `sensitive`

All requests should be classified by sensitivity before any external provider fanout is enabled.
