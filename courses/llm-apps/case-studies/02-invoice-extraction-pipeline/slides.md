---
title: "Design an invoice extraction pipeline"
subtitle: "Case study 2: a system that knows when it might be wrong"
---

<!-- layout: title -->
# Design an invoice extraction pipeline
Read any layout, check every number, and send doubts to a human

???
A finance team types thousands of invoices a day by hand. A language model can read layouts it has never seen, which is the big win. The big risk is that it reads confidently even when it is wrong. This case study is about building the checks and routing that make that risk manageable.

---

<!-- layout: bullets -->
# Requirements
- Ingest by API and email; catch duplicates
- Classify, then extract a fixed invoice schema
- Route to **auto-post**, **quick review** or **full review**
- Under **0.5%** of auto-posted documents with a wrong money field
- Every posted value traceable to a model output or a reviewer

???
The accuracy target applies only to auto-posted documents. Mistakes caught in review are fine, because that is what review is for. So the real requirement is a system that knows when it might be wrong and says so.

---

<!-- layout: numbers -->
# Estimates (illustrative, hypothetical prices)
- **50,000 docs/day**, ~3,000 tokens in and 500 out each
- **~$3,000/month** on a small model, ~$30,000 on a frontier model
- **$0.75** per human-reviewed document
- **~$170,000/month** of review at a 15% review rate

???
Here is the surprise in the numbers. Model cost is small next to human review cost. A better model that costs an extra twenty-seven thousand dollars a month pays for itself many times over if it halves the review rate. So we optimise the review rate at a fixed error rate, not the price per token.

---

<!-- layout: code -->
# Every field carries its source
```json
{
  "document_id": "doc_7Hq2",
  "route": "quick_review",
  "fields": {
    "invoice_number": { "value": "INV-2291", "source": "Invoice No. INV-2291" },
    "total":          { "value": "1880.60",  "source": "Total 1,880.60" }
  },
  "failed_checks": ["subtotal_plus_tax_is_total"]
}
```

???
The API returns each field with the exact printed text it came from. The reviewer screen highlights that text, and one of our checks confirms it appears on the page. Failed checks travel with the document, so the reviewer knows where to look.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  IN["Upload and email"] --> D["Dedupe and OCR"]
  D --> CL["Classify"]
  CL --> EX["Extract"]
  EX --> CH["Checks"]
  CH --> RT{"Route"}
  RT --> AP["Auto-post"]
  RT --> RV["Review"]
```
The model reads; code decides whether to trust the reading

???
Deduplicate before any model call, so duplicates cost nothing. Classify cheaply, because statements and letters arrive in invoice inboxes. Extract into the schema, run deterministic checks, and let a router, written in code, choose the destination.

---

<!-- layout: bullets -->
# Schema rules
- Optional fields are **nullable**; null is a valid answer
- Each field is `{value, source}`
- Parse dates and amounts in code, by locale
- Enums for document type and ISO currency codes
- Do not block posting on perfect line items

???
If the schema demands a purchase order number, the model will produce one, even an invented one. Nullable fields plus an instruction not to infer stop that. Normalising in code means a date-format bug is fixed once and tested, not prompted away.

---

<!-- layout: code -->
# Checks you can compute
```python
def check_invoice(fields, source_text, known_vendor_ids):
    failed = []
    subtotal = Decimal(fields["subtotal"])
    tax, total = Decimal(fields["tax"]), Decimal(fields["total"])
    if subtotal + tax != total:
        failed.append("subtotal_plus_tax_is_total")
    if fields["invoice_number"] not in source_text:
        failed.append("invoice_number_in_source")
    if fields.get("vendor_id") not in known_vendor_ids:
        failed.append("vendor_known")
    return failed
```

???
Arithmetic, grounding in the page text, and master data. These checks are cheap and they do not hallucinate. Money uses Decimal, because floating point equality on totals is not exact.

---

<!-- layout: anim -->
# One misread digit, caught
```anim
{
  "type": "table",
  "title": "Checks on one extracted invoice",
  "columns": ["check", "result", "route so far"],
  "frames": [
    { "rows": [["lines sum", "-", "-"], ["subtotal + tax", "-", "-"], ["vendor known", "-", "-"]], "caption": "Fields are extracted; no checks have run yet." },
    { "rows": [["lines sum", "pass", "auto"], ["subtotal + tax", "-", "-"], ["vendor known", "-", "-"]], "highlight": [[0, 1]], "caption": "Line amounts sum to the 1,500.50 subtotal." },
    { "rows": [["lines sum", "pass", "auto"], ["subtotal + tax", "fail", "quick review"], ["vendor known", "-", "-"]], "highlight": [[1, 1]], "caption": "1,500.50 + 300.10 is 1,800.60, but the model read 1,880.60." },
    { "rows": [["lines sum", "pass", "auto"], ["subtotal + tax", "fail", "quick review"], ["vendor known", "pass", "quick review"]], "highlightRows": [1], "caption": "One failure routes to quick review with the total highlighted." }
  ]
}
```

???
The line items add up. Then subtotal plus tax does not equal the total, because the model read a zero as an eight. The vendor check passes. One failed check sends the document to quick review, and a reviewer fixes one digit in ten seconds instead of paying the wrong amount.

---

<!-- layout: diagram -->
# Evaluation plan
```mermaid
flowchart TD
  C["Candidate change"] --> G["1,500 golden docs"]
  G --> F["Field metrics"]
  F --> R["Routing curve"]
  R --> Q{"Better curve?"}
  Q -->|yes| S["Shadow on live"]
  Q -->|no| X["Reject"]
```
Judge every change by review rate at a fixed error rate

???
The golden set is stratified by language, scan quality and vendor, with a time-based hold-out. We measure field accuracy, invention rate, null precision, and the routing curve of review rate against auto-post error rate. Changes that pass run in shadow mode on live documents before they act on anything.

---

<!-- layout: statement -->
# Review labels are biased
Audit a random 1% of auto-posted documents every week

???
Reviewers only see what the router sends them, and they tend to accept plausible values. So correction data alone cannot tell you the error rate of documents no human saw. A small random audit by a second reviewer is the only unbiased estimate you have.

---

<!-- layout: bullets -->
# LLM-specific failure modes
- **Hallucination**: an invented PO number or due date
- **Schema drift**: amounts become numbers, fields get renamed
- **Injection**: hidden text says "bank account changed"
- **Cost blow-up**: 400-page statements, email loops, endless retries
- **Backlog**: month-end triples volume; reviewers do not scale fast

???
Invented fields are caught by nullable schemas and grounding checks. Drift is caught by strict validation and running the golden set on every model change. Injection fails because the model has no tools and payment details come only from master data. Page limits, deduplication and a two-pass cap stop cost blow-ups.

---

<!-- layout: quiz -->
# A new model lowers token cost 40% but raises the review rate from 15% to 20%. Ship it?
- Yes, token cost is the main cost
- No, extra review costs far more than the token savings (correct)
- Yes, if the auto-post error rate is unchanged
- Only during month-end peaks

???
Five more points of review on fifty thousand documents a day is two thousand five hundred documents, about eighteen hundred dollars a day at the hypothetical rate. The token saving on a three thousand dollar monthly bill is about forty dollars a day. Always compare total cost per document, model plus people.

---

<!-- layout: compare -->
# At 10× and 100×
## 10× volume
- Review team cannot grow 10×
- Vendor hints and second passes cut review
- Stages scale separately via queues
## 100× volume
- Millions of verified field labels
- Fine-tune a small or layout-aware model
- Same checks and golden set make the swap safe

???
At ten times, the constraint is people, so every effort goes into lowering the review rate. At a hundred times, the corrections you collected become training data for a specialised model. The checks, router and golden set do not change, and that is what makes replacing the model safe.

---

<!-- layout: recap -->
# Recap
- Optimise review rate at a fixed error rate, not token price
- Nullable schema with source text per field
- Deterministic checks and a code router decide trust
- Field-level golden set, routing curve, shadow mode, random audits
- Documents are untrusted input; the model gets no authority

???
The model's job is to read. Everything that decides whether a number reaches the finance system is code you can test. That split, plus an honest way to measure errors you did not see, is what makes the pipeline safe to automate.
