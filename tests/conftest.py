"""Keep functional tests independent of the developer's private verifier mode."""
import pytest


@pytest.fixture(autouse=True)
def isolated_verifier_configuration(monkeypatch):
    monkeypatch.setenv('ASLOOB_SEMANTIC_VERIFIER', 'off')
    monkeypatch.setenv('ASLOOB_VERIFIER_ENGINE', 'torch')
    monkeypatch.setenv('ASLOOB_VERIFIER_THRESHOLD', '0.88')
    monkeypatch.setenv('ASLOOB_VERIFIER_THREADS', '4')
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    monkeypatch.setenv('ASLOOB_PARAPHRASE_ENABLED', 'false')
