import pytest
from android_dashboard.scenario_engine import ScenarioEngine, GeneratedEmail
from android_dashboard.llm_provider import FakeLLMProvider
from android_dashboard.forward_repository import (
    ScenarioRepository, AccountProgressRepository, MatchPhraseRepository,
)


@pytest.fixture
def db(tmp_path):
    from android_dashboard.db import Database
    from android_dashboard.migrations import apply_migrations
    database = Database(tmp_path / "dashboard.sqlite3")
    apply_migrations(database)
    return database


@pytest.fixture
def engine(db):
    scenario_repo = ScenarioRepository(db)
    progress_repo = AccountProgressRepository(db)
    phrase_repo = MatchPhraseRepository(db)
    llm = FakeLLMProvider("Subject: Long time no see\nBody: Hey there, last time we had hotpot together was last summer, how have you been?")
    return ScenarioEngine(scenario_repo, progress_repo, phrase_repo, llm)


def test_select_first_scenario_for_new_account(engine):
    scenario, stage = engine.select_scenario_stage("new@example.com")
    assert scenario.slug == "老朋友"
    assert stage.stage == 1


def test_select_advances_to_next_stage(engine):
    engine.advance_after_send("test@example.com", "老朋友", stage=1)
    scenario, stage = engine.select_scenario_stage("test@example.com")
    assert scenario.slug == "老朋友"
    assert stage.stage == 2


def test_select_switches_scenario_after_completion(engine):
    engine.advance_after_send("test@example.com", "老朋友", stage=1)
    engine.advance_after_send("test@example.com", "老朋友", stage=2)
    engine.advance_after_send("test@example.com", "老朋友", stage=3)
    scenario, stage = engine.select_scenario_stage("test@example.com")
    assert scenario.slug == "网友"
    assert stage.stage == 1


def test_generate_email_returns_complete_result(engine):
    result = engine.generate_email("test@example.com")
    assert isinstance(result, GeneratedEmail)
    assert result.scenario_slug == "老朋友"
    assert result.stage == 1
    assert result.subject
    assert result.body
    assert result.match_phrase
    assert result.match_phrase in result.body


def test_generate_email_with_fixed_scenario(engine):
    result = engine.generate_email("test@example.com", scenario_slug="网友")
    assert result.scenario_slug == "网友"
    assert result.stage == 1
