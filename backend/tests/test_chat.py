import pytest
from app.models.data_presets import PRESET_AUDITS
from app.services.emission_engine import run_audit
from app.models.schemas import ChatRequest, ChatMessage
from app.services.chat_engine import process_chat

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
    assert "Critique" in res.reply
    assert "Boiler Steam Generation" in res.reply
    assert len(res.suggested_actions) > 0

def test_chat_hotspots():
    textile_audit = PRESET_AUDITS["textile"]
    audit_result = run_audit(textile_audit)
    
    req = ChatRequest(
        messages=[ChatMessage(role="user", content="Where is our biggest carbon emission coming from?")],
        audit_input=textile_audit,
        audit_result=audit_result,
    )
    res = process_chat(req)
    assert "Pareto Hotspot" in res.reply
    assert "Boiler Steam Generation" in res.reply

def test_chat_compliance():
    textile_audit = PRESET_AUDITS["textile"]
    audit_result = run_audit(textile_audit)
    
    req = ChatRequest(
        messages=[ChatMessage(role="user", content="What are our SEBI BRSR and ISO 14064 obligations?")],
        audit_input=textile_audit,
        audit_result=audit_result,
    )
    res = process_chat(req)
    assert "BRSR" in res.reply
    assert "Principle 6" in res.reply
