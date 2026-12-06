"""Tests for guardian/llm.py with the network layer fully mocked.

No real LLM calls are made; urllib.request.urlopen is patched per test.
"""

import json
from unittest import mock

from guardian.llm import suggest_via_llm


def _urlopen_mock(body: str) -> mock.Mock:
    """Return a mock context manager for urllib.request.urlopen."""
    resp = mock.Mock()
    resp.read.return_value = body.encode()
    cm = mock.MagicMock()
    cm.__enter__.return_value = resp
    cm.__exit__.return_value = False
    return cm


def test_ollama_returns_suggestion(monkeypatch):
    monkeypatch.setenv("GUARDIAN_LLM", "ollama")
    body = json.dumps({"response": '{"suggestion": "feat: add login", "reason": "shape"}'})
    with mock.patch("guardian.llm.urllib.request.urlopen", return_value=_urlopen_mock(body)) as m:
        assert suggest_via_llm("added stuff") == "feat: add login"
    assert m.called


def test_ollama_malformed_response_returns_none(monkeypatch):
    monkeypatch.setenv("GUARDIAN_LLM", "ollama")
    with mock.patch("guardian.llm.urllib.request.urlopen", return_value=_urlopen_mock("no json here")):
        assert suggest_via_llm("added stuff") is None


def test_openai_with_key_returns_suggestion(monkeypatch):
    monkeypatch.setenv("GUARDIAN_LLM", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    body = json.dumps(
        {"choices": [{"message": {"content": '{"suggestion": "fix: the login bug", "reason": "r"}'}}]}
    )
    with mock.patch("guardian.llm.urllib.request.urlopen", return_value=_urlopen_mock(body)) as m:
        assert suggest_via_llm("added stuff") == "fix: the login bug"
    assert m.called


def test_openai_without_key_returns_none(monkeypatch):
    monkeypatch.setenv("GUARDIAN_LLM", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with mock.patch("guardian.llm.urllib.request.urlopen") as m:
        assert suggest_via_llm("added stuff") is None
    assert not m.called


def test_gemini_with_key_returns_suggestion(monkeypatch):
    monkeypatch.setenv("GUARDIAN_LLM", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    body = json.dumps(
        {"candidates": [{"content": {"parts": [{"text": '{"suggestion": "chore: update deps", "reason": "r"}'}]}}]}
    )
    with mock.patch("guardian.llm.urllib.request.urlopen", return_value=_urlopen_mock(body)) as m:
        assert suggest_via_llm("added stuff") == "chore: update deps"
    assert m.called


def test_gemini_without_key_returns_none(monkeypatch):
    monkeypatch.setenv("GUARDIAN_LLM", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with mock.patch("guardian.llm.urllib.request.urlopen") as m:
        assert suggest_via_llm("added stuff") is None
    assert not m.called


def test_unknown_provider_returns_none(monkeypatch):
    monkeypatch.setenv("GUARDIAN_LLM", "anthropic")
    with mock.patch("guardian.llm.urllib.request.urlopen") as m:
        assert suggest_via_llm("added stuff") is None
    assert not m.called


def test_provider_failure_returns_none(monkeypatch):
    monkeypatch.setenv("GUARDIAN_LLM", "ollama")
    with mock.patch("guardian.llm.urllib.request.urlopen", side_effect=OSError("connection refused")):
        assert suggest_via_llm("added stuff") is None


def test_empty_suggestion_returns_none(monkeypatch):
    monkeypatch.setenv("GUARDIAN_LLM", "ollama")
    body = json.dumps({"response": '{"suggestion": "   ", "reason": "nothing to say"}'})
    with mock.patch("guardian.llm.urllib.request.urlopen", return_value=_urlopen_mock(body)):
        assert suggest_via_llm("added stuff") is None
