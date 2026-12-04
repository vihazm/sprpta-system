"""Checks for the AI pieces that need neither a database nor a running model."""

from unittest.mock import patch

import httpx
import pytest

from app.services import ai_adapter, policy_rag
from app.services.pii import strip_pii

CLAUSES = [
    {"ref": "DEMO-01", "clause_text": "Issue a ticket after taking the fare."},
    {"ref": "DEMO-02", "clause_text": "Display the route number."},
]


def test_personal_identifiers_are_removed():
    text = "Call 0771234567 or +94 77 123 4567 or mail kamala@example.com. NIC 912345678V, bus NB-1234."
    cleaned = strip_pii(text)
    assert cleaned == "Call [phone] or [phone] or mail [email]. NIC [id number], bus [vehicle number]."
    assert strip_pii("The conductor was rude at 6 pm on route 138.") == "The conductor was rude at 6 pm on route 138."
    assert strip_pii("Bus 250-1234 on 12-2024 and 10 2026.") == "Bus [vehicle number] on 12-2024 and 10 2026."
    assert strip_pii("ඇමතුම \u0de6\u0de7\u0de7\u0de9\u0de8\u0de9\u0de8\u0de9\u0de8\u0de9") == "ඇමතුම [phone]"


def test_the_model_can_only_cite_clauses_that_were_retrieved():
    answer = {"suggestion": " Check the ticket. ", "cited": ["C1"]}
    with patch.object(ai_adapter, "chat_json", return_value=answer) as chat:
        assert policy_rag.write_suggestion("complaint", CLAUSES, 0) == ("Check the ticket.", [0])
    assert chat.call_args.args[1]["properties"]["cited"]["items"] == {"enum": ["C1", "C2"]}
    assert "DEMO-02" in chat.call_args.args[0][1]["content"]

    with patch.object(ai_adapter, "chat_json", return_value={"suggestion": "x", "cited": ["C3"]}):
        with pytest.raises(ai_adapter.AiUnavailable):
            policy_rag.write_suggestion("complaint", CLAUSES, 0)


def test_an_empty_citation_list_means_no_clause_applies():
    with patch.object(ai_adapter, "chat_json", return_value={"suggestion": "Maybe.", "cited": []}):
        assert policy_rag.write_suggestion("complaint", CLAUSES, 0) == ("", [])


def test_model_failures_become_one_clear_error():
    with patch("httpx.post", side_effect=httpx.ConnectError("down")):
        with pytest.raises(ai_adapter.AiUnavailable):
            ai_adapter.embed(["x"])
    with patch("httpx.post", side_effect=httpx.ReadTimeout("slow")):
        with pytest.raises(ai_adapter.AiTimeout):
            ai_adapter.embed(["x"])
    with pytest.raises(ai_adapter.AiTimeout):
        ai_adapter.embed(["x"], deadline=0)  # the response limit was already used up

    wrong_size = httpx.Response(200, json={"embeddings": [[0.1, 0.2]]}, request=httpx.Request("POST", "http://x"))
    with patch("httpx.post", return_value=wrong_size):
        with pytest.raises(ai_adapter.AiUnavailable):
            ai_adapter.embed(["x"])


def test_the_suggestion_language_is_stated_and_clause_ids_are_removed():
    sinhala = "බස් රථයේ මාර්ග අංකය පෙන්වා තිබුණේ නැහැ."
    answer = {"suggestion": "Check the display (C1) as per C2.", "cited": ["C1"]}
    with patch.object(ai_adapter, "chat_json", return_value=answer) as chat:
        assert policy_rag.write_suggestion(sinhala, CLAUSES, 0, "Staff behaviour")[0] == "Check the display as per."
    system_prompt = chat.call_args.args[0][0]["content"]
    assert "Sinhala script" in system_prompt and "{language}" not in system_prompt
    assert "written in English" in policy_rag.prompt_for("The bus had no route number.")


def test_rerank_puts_the_clause_that_names_the_complaint_first():
    generic = {"clause_text": "Non-availability of the log sheet in the bus.", "similarity": 0.72}
    exact = {"clause_text": "The driver shall not use a mobile telephone while driving the omnibus.", "similarity": 0.61}
    other = {"clause_text": "Failure to keep the permit label in the bus.", "similarity": 0.60}
    ranked = policy_rag.rerank("The driver was using a mobile telephone while driving.", [generic, exact, other])
    assert ranked[0] is exact and len(ranked) == 3


def test_rerank_keeps_the_order_when_there_are_no_english_words_to_compare():
    first, second = {"clause_text": "Rule one.", "similarity": 0.7}, {"clause_text": "Rule two.", "similarity": 0.6}
    assert policy_rag.rerank("බස් රථයේ ටිකට් දුන්නේ නැහැ.", [first, second]) == [first, second]
    assert policy_rag.rerank("A ticket was missing.", [first]) == [first]
