# Starr Health Claims Copilot — Architecture

## Architecture

``` mermaid
flowchart TB
    DOC[Claim Documents] --> Q[Job Queue]
    Q --> ING[Document Ingestion<br/>OCR / Vision]
    ING --> RULES[Deterministic Rules Engine]
    ING --> LLM[LLM Clause Reasoning<br/>with Citations]
    POLICY[(Policy Wording)] --> LLM
    RULES --> FRAUD[Fraud Signals]
    LLM --> FRAUD
    FRAUD --> WB[Officer Workbench]
    WB --> SOAP[SOAP Core Adapter]
    SOAP <--> CORE[(Insurance Core System)]
    ING -.-> AUD[(Audit Log)]
    FRAUD -.-> AUD
    WB -.-> AUD
    SOAP -.-> AUD
    AUD --> EVAL[Gold-set Evaluation]
```

## Processing Workflow

  -----------------------------------------------------------------------
  Step                                Process
  ----------------------------------- -----------------------------------
  1                                   Receive claim documents and create
                                      a processing job.

  2                                   Queue the job for asynchronous
                                      document ingestion.

  3                                   Extract information from documents
                                      using OCR or a vision model.

  4                                   Run deterministic claim rules and
                                      LLM policy-clause reasoning with
                                      citations.

  5                                   Generate fraud indicators for
                                      possible anomalies.

  6                                   Present the evidence and results in
                                      the officer workbench.

  7                                   Submit the officer-approved
                                      decision through the SOAP core
                                      adapter.

  8                                   Record processing events in the
                                      audit log and evaluate results
                                      against the gold set.
  -----------------------------------------------------------------------

## Main Components

  -----------------------------------------------------------------------
  Component                           Purpose
  ----------------------------------- -----------------------------------
  Job Queue                           Supports asynchronous processing.

  OCR / Vision                        Extracts information from claim
                                      documents.

  Deterministic Rules Engine          Applies claim rules and calculates
                                      the payable amount.

  LLM Reasoning                       Explains relevant policy clauses
                                      and provides citations.

  Fraud Signals                       Highlights anomalies for
                                      investigation.

  Officer Workbench                   Supports human review and approval.

  SOAP Core Adapter                   Communicates approved decisions
                                      with the insurance core system.

  Audit Log                           Maintains traceability of
                                      processing and decisions.

  Gold-set Evaluation                 Measures system performance against
                                      reference cases.
  -----------------------------------------------------------------------

## Core Data Model

  -----------------------------------------------------------------------
  Data                                Description
  ----------------------------------- -----------------------------------
  Claim                               Claim identifier and submitted
                                      claim information.

  Claim Document                      Original document and extracted
                                      content.

  Policy Wording                      Policy text and clause references
                                      used for reasoning.

  Rule Result                         Deterministic decision and payable
                                      calculation.

  LLM Explanation                     Clause-based explanation with
                                      citations.

  Fraud Signal                        Potential anomaly identified for
                                      officer review.

  Officer Decision                    Reviewed and approved claim
                                      outcome.

  Audit Event                         Record of processing, review, and
                                      core-system actions.
  -----------------------------------------------------------------------

## Safety Principles

-   The deterministic rules engine is the authority for the decision and
    payable calculation.
-   The LLM only explains policy clauses with citations; it must not
    change the deterministic result.
-   Fraud signals are indicators for investigation, not proof of fraud.
-   Officer approval is required before submitting a decision to the
    core system.
-   Audit records support traceability.
-   Gold-set evaluation is kept separate from live claim decisions.

## Design Trade-offs

  -----------------------------------------------------------------------
  Design choice           Benefit                 Trade-off
  ----------------------- ----------------------- -----------------------
  Asynchronous queue      Supports long-running   Requires job and
                          document processing.    failure management.

  Deterministic rules     Repeatable and          Rules need maintenance
                          auditable calculations. when policy
                                                  requirements change.

  LLM with citations      Helps explain policy    Requires evidence
                          wording.                checks and human
                                                  review.

  Officer approval        Adds human control      Adds a review step.
                          before submission.      

  Fraud indicators        Helps identify claims   May produce false
                          needing attention.      positives.

  Gold-set evaluation     Helps measure quality.  Requires reliable
                                                  labelled reference
                                                  cases.
  -----------------------------------------------------------------------
