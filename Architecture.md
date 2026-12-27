# Starr Health Claims Copilot — Architecture

## 1. Purpose and scope

This document describes the target architecture for the Starr Health Claims Copilot. The system assists claims officers by extracting evidence from claim documents, applying deterministic policy rules, explaining relevant policy clauses with citations, detecting fraud indicators, and preparing reviewed decisions for submission to the SOAP core system.

The Copilot is decision support. It must preserve human review and must not silently treat an automated recommendation or a gold-set reference as an officer-approved decision.

## 2. Architecture diagram

flowchart TB
    UP[Claim documents] --> Q[[Job queue]]
    Q --> ING[Document ingestion<br/>OCR or vision model]
    ING --> RUL[Deterministic rules engine]
    POL[(Policy wording)] --> LLM
    RUL --> LLM[LLM clause reasoning<br/>with citations]
    LLM --> FRD[Fraud signals]
    FRD --> WB[Officer workbench]
    WB --> SOAP[SOAP core adapter]
    SOAP <--> CORE[(Insurance core system)]
    ING -.-> AUD[(Audit log)]
    FRD -.-> AUD
    WB -.-> AUD
    SOAP -.-> AUD
    AUD --> EV[Evals against gold set]

![alt text](image-3.png)
```

### Processing sequence

1. **Intake:** The API validates the claim identifier, policy number, file metadata and permitted source URLs. It creates a claim/job record and enqueues work.
2. **Queued ingestion:** Workers download permitted files, calculate hashes, store originals, and run OCR or a vision model asynchronously.
3. **Normalization:** Extracted values are normalized into a versioned claim-facts schema. Low-confidence or conflicting values are marked for officer verification; source page/image references are retained.
4. **Parallel assessment:** The deterministic rules engine calculates coverage and payable components. Clause reasoning retrieves relevant policy passages and produces a cited explanation. The LLM does not calculate or override payable amounts.
5. **Fraud signals:** Deterministic checks identify anomalies such as duplicate bills, impossible dates, total mismatches and name/age mismatches. A flag is an investigation signal, not proof of fraud.
6. **Officer workbench:** The officer sees source documents, extracted facts, confidence, policy clauses, calculations, fraud signals and any system recommendation. The officer can accept, change or query the recommendation with a reason.
7. **Core integration:** Only an authorized, reviewed decision is submitted through the SOAP adapter. The adapter records request identifiers, retries safe operations, and reconciles core status.
8. **Audit and evaluation:** Each material event is recorded. Evaluation compares system outputs with the benchmark without feeding benchmark answers into live adjudication.


##  Decision and safety invariants

1. The rules engine is the sole source of arithmetic payable calculations.
2. The LLM may explain and classify policy clauses, but its output is advisory and citation-bound.
3. A missing policy/member lookup, missing required facts or conflicting documents should lead to `query` or manual review, not guessed values.
4. Fraud flags are explainable indicators and must be reviewed; a flag alone is not a fraud finding.
5. Only an officer-approved decision may be sent to the SOAP core.
6. Every override, submission attempt, retry and reconciliation result is auditable.
7. Gold-set values are never substituted into a live claim result.
8. Reprocessing records the extractor, ruleset, prompt, model and policy versions used.

## Trade-offs and design decisions

| Decision | Benefit | Cost / trade-off |
|---|---|---|
| Async queue rather than synchronous processing | Handles large PDFs, slow OCR and retries without request timeouts | Requires queue operations, worker monitoring and job persistence |
| Deterministic rules for money | Reproducible, testable and auditable calculations | Policy rules must be carefully encoded and versioned |
| LLM for clause explanation, not arithmetic | Better natural-language explanations while containing hallucination risk | Retrieval quality and citation validation remain essential |
| Store source documents and field provenance | Supports officer verification and audit | More storage and data-governance work |
| Human approval before SOAP submission | Reduces risk of incorrect automated decisions reaching core | Adds officer workload and may increase turnaround time |
| Separate gold-set evaluation | Prevents benchmark leakage and measures actual system performance | Requires a maintained, versioned benchmark and evaluation pipeline |
| Durable queue and database for production | Survives restarts and supports multiple workers/instances | More infrastructure than an in-memory prototype |
| Append-only audit events | Supports traceability and incident investigation | Requires retention, access and privacy controls |

