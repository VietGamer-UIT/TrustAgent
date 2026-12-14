from forensics.config import Settings


def test_empty_env_values_fall_back(monkeypatch):
    # .env.example lists both key names; filling only one must still work.
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GOOGLE_API_KEY", "from-google")
    monkeypatch.setenv("DATABASE_URL", "")
    s = Settings(_env_file=None)
    assert s.gemini_api_key == "from-google"
    assert s.database_url.startswith("sqlite+aiosqlite:///")


def test_llm_needs_flag_and_key():
    assert not Settings(_env_file=None, trustagent_llm_extraction=False, gemini_api_key="k").llm_enabled
    assert not Settings(_env_file=None, trustagent_llm_extraction=True, gemini_api_key="").llm_enabled
    assert Settings(_env_file=None, trustagent_llm_extraction=True, gemini_api_key="k").llm_enabled


def test_vercel_marks_the_settings_serverless(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    assert Settings(_env_file=None).serverless
    monkeypatch.delenv("VERCEL")
    assert not Settings(_env_file=None).serverless
