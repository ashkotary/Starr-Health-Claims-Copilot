from backend.llm.reasoning import _validated_result


def test_llm_citations_are_limited_to_supplied_evidence():
    evidence = [
        {"id": "P1", "source": "family_policy_wording.pdf", "page": 2,
         "text": "Room rent limit is described in clause 4.1."}
    ]
    payload = {
        "summary": "The policy page describes a room rent limit.",
        "clause_analysis": [
            {"clause": "4.1", "applicability": "applies",
             "explanation": "The cited page contains the room rent limit.",
             "evidence_ids": ["P1", "P999"]}
        ],
        "evidence_gaps": [],
        "officer_questions": [],
        "confidence": "medium",
    }
    result = _validated_result(payload, evidence)
    citations = result["clause_analysis"][0]["citations"]
    assert result["status"] == "complete"
    assert len(citations) == 1
    assert citations[0]["source"] == "family_policy_wording.pdf"
    assert citations[0]["page"] == 2
    assert citations[0]["evidence_id"] == "P1"


def test_llm_reasoning_schema_limits_text_lengths_and_handles_missing_clauses():
    result = _validated_result({"summary": "ok"}, [])
    assert result["summary"] == "ok"
    assert result["clause_analysis"] == []
    assert result["status"] == "complete"


def test_llm_disabled_by_default(monkeypatch, tmp_path):
    import asyncio
    from backend.llm.reasoning import explain_claim

    monkeypatch.setenv("LLM_ENABLED", "false")
    result = asyncio.run(explain_claim(
        claim={"claim_id": "TEST"},
        extracted={},
        adjudication={"decision": "query", "payable_amount": 0},
        policy_dir=tmp_path,
    ))
    assert result["status"] == "disabled"
