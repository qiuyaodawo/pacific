# Multi-Video Comparison Matrix

## Purpose
Synthesize a workspace-level `comparison_matrix` artifact comparing multiple videos (e.g., product demos, architecture talks, benchmark runs) along uniform criteria.

## Planner Guidance
1. Call `workspace_list_media` to enumerate all ready media assets in the workspace.
2. Define 3-5 comparison dimensions relevant to the user's request.
3. For each dimension, run `timeline_search` across all target `media_id`s and read supporting transcripts (`timeline_read_transcript`).
4. Use `vision_inspect_frames` on demand to verify benchmark charts or UI differences.

## Executor Guidance
- Populate `videos`, `dimensions`, `matrix`, and `recommendation` in `schema.json`.
- Cite exact `media_id` and `citation_ms` for every matrix cell.

## Critic Checklist
- Ensure every video in the matrix is grounded via `claim_verify_deterministic`.
- Avoid unsubstantiated scores or missing citations.
