# Starr Health claims pack (India AI Open, Round 2, FDE Scale)

- claims/CLMxxx/: 60 claim files as received: scanned PDFs and phone photos (bills, discharge summaries, handwritten prescriptions, member ID cards, lab reports). File names say nothing about the content. Some claims have duplicated pages; some documents are inconsistent or tampered.
- claims_index.json: claim id, policy number and files for each claim.
- policies/: the three policy wordings (Starr Smart Health, Starr Family Floater, Starr Senior Care). Cite clause numbers.
- gold_set_20.json: expected decision (approve, partial, reject, query), payable amount and reason for the first 20 claims.

Member details (plan, age, sum insured, first policy start date) live in the core system: a SOAP service at the URL in the brief. Log in with username `sandbox`, password `starr-sandbox`. Sessions expire; responses take 2 to 6 seconds.
Decisions: approve = pay in full, partial = pay less than billed, reject = nothing payable, query = send back to an officer (inconsistent or suspicious documents).


## 2. Requirements

- Python 3.11 recommended (the supplied container uses Python 3.11).
- pip.
- Tesseract OCR for image/scanned-document OCR. On Debian/Ubuntu, install `tesseract-ocr`; add `tesseract-ocr-hin` if Hindi OCR is required and the language data is available.
- Docker Engine and Docker Compose plugin (optional).
- Network access only where required for the approved LLM endpoint or SOAP sandbox.

## 3. Quick setup

Run from the repository root (`starr-health-claims-copilot/`).

### Windows PowerShell ### Docker Compose
```powershell
python -m venv .venv
.venv\Scripts\Activate
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy .env.example .env
```

Start the app from the project root:

```bash
python -m uvicorn backend.main:app --reload --port 8000 --env-file .env
```


Open:

- Web workbench: http://127.0.0.1:8000
- OpenAPI / Swagger: http://127.0.0.1:8000/docs


### Docker Compose

```bash
docker compose up --build
```

Then open http://localhost:8000.

Stop the stack with:

```bash
docker compose down

LIVE-LINK  : https://starr-health-claims-copilot-ivp3drpa2-ashkotarys-projects.vercel.app/ 
API LIVE LINK : https://starr-health-claims-copilot-ivp3drpa2-ashkotarys-projects.vercel.app/docs

.env.example
# Evaluation hook (enable only in the test/deployment environment)
ENABLE_EVAL_ENDPOINT=true

# Starr SOAP sandbox. The adapter appends /core if you provide the service root.
CORE_SOAP_URL=https://d1zpa9eaxy19y4.cloudfront.net
CORE_USERNAME=sandbox
CORE_PASSWORD=replace-with-secret

# Optional LLM policy explanation (disabled by default)
LLM_ENABLED=true
LLM_API_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=
LLM_MODEL=gpt-4o-mini
LLM_TIMEOUT_SECONDS=45


## Test logins and credentials

There is **no application-level officer username/password login** in this build. The workbench is not protected by a user authentication or role-based access-control layer. Do not expose it to the public internet or use real patient data until authentication and authorization are implemented.

The separate **SOAP sandbox integration** uses these test account values:

| Setting | Sandbox value |
|---|---|
| SOAP username | `sandbox` |
| SOAP password | Obtain/use the sandbox password supplied to your team; place it in `CORE_PASSWORD` |
| SOAP service root | `https://d1zpa9eaxy19y4.cloudfront.net` |

These are core-system integration credentials, not workbench login credentials. Keep the password in a secret manager or a local, untracked `.env` file.

## Test suite

Run the tests from the repository root:

```bash
python -m pytest -q
```

**Recorded verification for this README revision:** `8 passed` (local test run against the project archive; no live SOAP network call was part of this test run).

The tests cover:

- Presence of all 60 indexed claim folders
- Presence of the 20-record gold set
- Gold-set indexing and known reference values
- SOAP envelope namespace and operation serialization
- Unknown policy-plan handling (must route to query rather than guessing)
- Senior co-pay, Family Floater no-co-pay, and cataract sub-limit rule examples

The test suite validates selected deterministic behavior. It does not establish production readiness, OCR accuracy across all documents, or live sandbox connectivity.

## Feature status

Status below reflects the source code in this project archive, not a future-state architecture.

| Capability | Status | Notes |
|---|---|---|
| Claims dataset | Implemented | 60 claim folders (`CLM001`–`CLM060`), claims index, and 20-claim gold set are included. |
| PDF text extraction | Implemented baseline | Uses PyMuPDF; scanned PDFs fall back to Tesseract OCR when available. |
| Image OCR | Implemented baseline | Uses Tesseract through `pytesseract`. |
| Document classification | Implemented baseline | Keyword-based classification into document categories. |
| Field extraction | Implemented baseline | Regex/heuristic extraction; verify values against source documents. |
| Deterministic policy rules | Partially implemented | Plan-specific limits, co-pay, selected waiting periods, non-payables and conditional proportional deduction are represented. Inputs and policy mapping must be verified. |
| LLM policy-clause reasoning with citations | Not implemented | No runtime LLM provider/client or generated clause reasoning is wired into this build. |
| Fraud signals | Implemented baseline | Duplicate-file hash and selected inconsistency signals; flags are review indicators, not proof of fraud. |
| Officer decision override | Implemented | Decision endpoint supports `approve`, `partial`, `reject`, and `query`, with a reason. |
| SOAP policy lookup | Implemented; live connection unverified | Adapter supports login and member/policy lookup. Verify against the sandbox from the deployment network. |
| SOAP decision submission | Implemented; live connection unverified | Explicit officer-triggered submission; no automatic submission after adjudication. |
| SOAP status lookup | Implemented; live connection unverified | Status endpoint calls the core adapter. |
| Audit events | Implemented baseline | Local event store; not a tamper-evident or centrally managed audit service. |
| Gold-set lookup | Implemented | Gold reference is displayed separately and is not substituted for the live result. |
| Evaluator API | Implemented | Feature-flagged with `ENABLE_EVAL_ENDPOINT`; see API contract below. |
| Durable asynchronous queue | Not implemented | Uses FastAPI `BackgroundTasks` and in-memory job/claim dictionaries. Jobs are not restart-safe or horizontally coordinated. |
| Production authentication / RBAC | Not implemented | No officer login or role permissions. |
| Production database / object storage | Not implemented | Local files and in-memory state are used in this prototype. |

<img width="1315" height="782" alt="image" src="https://github.com/user-attachments/assets/80cdad85-5a8e-4d96-a7c4-34ffc001f4a4" />

## AI usage log

This section records the AI-related behavior present in this codebase.

| Area | Current implementation | AI / model usage |
|---|---|---|
| PDF/image ingestion | PyMuPDF, Pillow, Tesseract OCR | OCR engine; no hosted generative model call |
| Document classification | Keyword rules | Deterministic; no LLM |
| Field extraction | Regular expressions and heuristics | Deterministic baseline; no LLM or vision-language model |
| Claim adjudication | Python policy-rule engine | Deterministic calculations; no LLM-generated decision |
| Fraud review | Hash and rule-based signals | Deterministic flags; no AI fraud model |
| Clause explanations/citations | Rule output and policy clause identifiers | No LLM clause-reasoning component currently connected |
| Development assistance | Project documentation and code may be AI-assisted | Human review and tests remain required; do not treat generated code as independently validated |
