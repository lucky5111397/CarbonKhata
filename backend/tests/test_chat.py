import pytest
from app.models.data_presets import PRESET_AUDITS
from app.services.emission_engine import run_audit
from app.models.schemas import ChatRequest, ChatMessage
from app.services.chat_engine import process_chat, _generate_expert_response

def test_expert_engine_rules():
    textile_audit = PRESET_AUDITS["textile"]
    audit_result = run_audit(textile_audit)
    
    # Critique rule references the actual top stage from run_audit (High-Temperature Jet Dyeing Bath).
    req = ChatRequest(messages=[ChatMessage(role="user", content="Critique our plant operational inefficiencies")], audit_input=textile_audit, audit_result=audit_result)
    res = _generate_expert_response("Critique our plant operational inefficiencies", req)
    assert "Critique" in res.reply
    assert audit_result.stage_breakdowns[0].stage_name in res.reply

    # Hotspot rule
    req = ChatRequest(messages=[ChatMessage(role="user", content="Where is our biggest carbon emission coming from?")], audit_input=textile_audit, audit_result=audit_result)
    res = _generate_expert_response("Where is our biggest carbon emission coming from?", req)
    assert "Pareto Hotspot" in res.reply
    assert "Boiler Steam Generation" in res.reply

    # Compliance rule
    req = ChatRequest(messages=[ChatMessage(role="user", content="What are our SEBI BRSR and ISO 14064 obligations?")], audit_input=textile_audit, audit_result=audit_result)
    res = _generate_expert_response("What are our SEBI BRSR and ISO 14064 obligations?", req)
    assert "BRSR" in res.reply
    assert "Principle 6" in res.reply

    # GHG reuse rule
    req = ChatRequest(messages=[ChatMessage(role="user", content="how are green house gases reused?")], audit_input=textile_audit, audit_result=audit_result)
    res = _generate_expert_response("how are green house gases reused?", req)
    assert "Greenhouse Gas" in res.reply or "Flue Gas" in res.reply

def test_chat_critique():
    textile_audit = PRESET_AUDITS["textile"]
    audit_result = run_audit(textile_audit)
    
    req = ChatRequest(
        messages=[ChatMessage(role="user", content="Critique our plant operational inefficiencies")],
        audit_input=textile_audit,
        audit_result=audit_result,
    )
    res = process_chat(req)
    assert res.reply is not None
    assert len(res.reply) > 40
    assert len(res.suggested_actions) > 0
    assert res.engine in ["manual_mode", "amd_tokenlab", "gemini"]

def test_chat_hotspots():
    textile_audit = PRESET_AUDITS["textile"]
    audit_result = run_audit(textile_audit)
    
    req = ChatRequest(
        messages=[ChatMessage(role="user", content="Where is our biggest carbon emission coming from?")],
        audit_input=textile_audit,
        audit_result=audit_result,
    )
    res = process_chat(req)
    assert "Boiler" in res.reply or "Steam" in res.reply
    assert len(res.suggested_actions) > 0

def test_chat_compliance():
    textile_audit = PRESET_AUDITS["textile"]
    audit_result = run_audit(textile_audit)
    
    req = ChatRequest(
        messages=[ChatMessage(role="user", content="What are our SEBI BRSR and ISO 14064 obligations?")],
        audit_input=textile_audit,
        audit_result=audit_result,
    )
    res = process_chat(req)
    assert "BRSR" in res.reply or "ISO" in res.reply or "14064" in res.reply
    assert len(res.suggested_actions) > 0
