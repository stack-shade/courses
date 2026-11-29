# Lesson quality checklist

A lesson moves from `draft` to `review` when the author has checked every item below. It moves to `published` when a second person has checked them too.

## Correctness

- [ ] Every technical claim is accurate, and the claims most likely to be wrong are backed by a primary source.
- [ ] Every number has units and stated assumptions. The arithmetic has been recomputed.
- [ ] Product-specific behaviour (for example a Redis or Kafka default) names the product and version, or is phrased generally.
- [ ] Estimates are labelled as estimates. Hypothetical prices are labelled hypothetical.

## Teaching

- [ ] The lesson opens with a concrete problem, not a definition.
- [ ] Terms are defined on first use and match the [glossary](../../courses/system-design/glossary.md) where it applies.
- [ ] The mental model comes before the precise detail.
- [ ] Every diagram explains something, and the sentence after it says what to notice.
- [ ] The worked example can be followed step by step without outside help.
- [ ] Trade-offs and failure modes are explicit: when it works, when it breaks, what it costs.
- [ ] The knowledge check tests understanding (why, what if), not just recall.

## Format

- [ ] Front matter and section order follow the [content format](content-format.md).
- [ ] `python3 scripts/validate-content.py` passes.
- [ ] Headings form a correct hierarchy (one H1, then H2, then H3).
- [ ] Images have alt text. Diagrams do not rely on colour alone.
- [ ] The matching slide deck agrees with the lesson.

## Honesty

- [ ] `status` and `lastReviewed` are true.
- [ ] Open questions and simplifications are stated, not hidden.
- [ ] No text, figures or slides are copied from another source.
