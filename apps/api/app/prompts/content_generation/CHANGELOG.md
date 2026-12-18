# content_generation

## v1 — 2026-12-18
First version (Phase 6A.3). Exercises, flashcards and notions drafted from a lesson's text or
an uploaded PDF; output revalidated per exercise type and anchored in the source (DEC-026).
Evaluated only with the MockProvider so far: the quality suite (AI_ARCHITECTURE §18) runs when
a real provider is chosen (Phase 10).

## v2 — 2026-12-19
The model first identifies the lesson's teaching point (grammar, vocabulary theme, reading)
and trains that point: grammar lessons get rule-application items (conjugation in context,
choice of form, word order, transformations) on new sentences, not blanks of random words.
Worksheets are not copied. Explanations in French are required. The task now carries the
lesson's title and objective. Same output schema as v1. Written for the first real provider
(Gemini, DEC-068).
