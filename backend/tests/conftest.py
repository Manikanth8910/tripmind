import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate_live_providers_for_tests(monkeypatch):
    """
    Keep offline/curated automated tests hermetic and prevent pytest runs from
    polluting live Hindsight Cloud banks or hitting external paid APIs unless a
    test explicitly monkeypatches credentials inside the test itself.
    """
    settings = get_settings()
    monkeypatch.setattr(settings, "RAILWAY_API_KEY", None)
    monkeypatch.setattr(settings, "RAILWAY_API_URL", None)
    monkeypatch.setattr(settings, "RAILWAY_API_HOST", None)
    monkeypatch.setattr(settings, "RAILWAY_LIVE_STATUS_URL", None)
    monkeypatch.setattr(settings, "HINDSIGHT_API_KEY", None)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)
    monkeypatch.setattr(settings, "AZURE_OPENAI_API_KEY", None)
    monkeypatch.setattr(settings, "AZURE_OPENAI_ENDPOINT", None)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", None)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", None)
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", None)
