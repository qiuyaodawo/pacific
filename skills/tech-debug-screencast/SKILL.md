# Tech Debug Screencast Analyzer

## Purpose
Inspect technical screencasts, terminal sessions, and IDE debugging videos to produce a `structured_report` detailing reproduction steps, observed errors, root cause analysis, and actionable fixes.

## Planner Guidance
1. Load chapters (`timeline_get_chapters`) and search for error/exception mentions (`timeline_search`).
2. Because `vision_mode` is `high`, proactively call `vision_inspect_frames` on segments containing terminal output, stack traces, or code edits.
3. Cross-reference spoken narration (`timeline_read_transcript`) with visual evidence.

## Executor Guidance
- Capture exact error messages, file paths, and commands observed in frames.
- Populate `steps`, `root_cause`, `fix_recommendations`, and `code_snippets` in `schema.json`.

## Critic Checklist
- Verify all cited timestamps against `claim_verify_deterministic`.
- Confirm root cause is supported by both transcript and visual frame observations where applicable.
