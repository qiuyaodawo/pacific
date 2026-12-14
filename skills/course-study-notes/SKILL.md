# Course Study Notes & Flashcards

## Purpose
Transform one or more educational videos into a structured `study_deck` artifact containing an executive summary, core concepts, spaced-repetition flashcards, and comprehension quiz questions.

## Planner Guidance
1. List media in the workspace and inspect semantic chapters (`timeline_get_chapters`).
2. Search for core topics and definitions (`timeline_search`).
3. Read L0 transcripts (`timeline_read_transcript`) for key chapters.
4. When the speaker refers to slides, equations, or diagrams ("as shown here", "on this chart"), call `vision_inspect_frames` on that range.

## Executor Guidance
- Produce concise, accurate definitions and Q&A flashcards.
- Include `media_id`, `start_ms`, and `end_ms` for every concept and flashcard.
- Output must strictly conform to `schema.json`.

## Critic Checklist
- Verify all claims via `claim_verify_deterministic`.
- Ensure no fabricated timestamps or ungrounded facts.
