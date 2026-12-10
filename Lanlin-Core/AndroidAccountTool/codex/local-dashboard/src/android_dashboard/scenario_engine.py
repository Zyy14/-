"""Scenario selection, LLM email generation, and progression tracking.

This module bridges the scenario/stage data model with the LLM provider
to produce complete email content for forwarding checks.  It runs
synchronously inside the daemon thread used by ForwardTaskService.
"""

from __future__ import annotations

from dataclasses import dataclass

from .forwarding import (
    Scenario,
    ScenarioStage,
    generate_match_phrase,
    parse_llm_output,
)
from .forward_repository import (
    AccountProgressRepository,
    MatchPhraseRepository,
    ScenarioRepository,
)
from .llm_provider import LLMProvider


_MATCH_PHRASE_INSTRUCTION = """
---
IMPORTANT: You MUST include the following sentence verbatim in the email body:
"{match_phrase}"
Weave it naturally into the text — do not make it look forced or out of place.

Output format (follow this exactly):
Subject: <email subject>
Body: <email body>
""".strip()


@dataclass
class GeneratedEmail:
    scenario_slug: str
    stage: int
    match_phrase: str
    subject: str
    body: str
    llm_provider: str
    llm_model: str
    prompt_used: str


class ScenarioEngine:
    def __init__(
        self,
        scenario_repo: ScenarioRepository,
        progress_repo: AccountProgressRepository,
        phrase_repo: MatchPhraseRepository,
        llm_provider: LLMProvider,
    ) -> None:
        self.scenario_repo = scenario_repo
        self.progress_repo = progress_repo
        self.phrase_repo = phrase_repo
        self.llm = llm_provider

    def select_scenario_stage(
        self, email: str, *, scenario_slug: str | None = None, stage: int | None = None,
    ) -> tuple[Scenario, ScenarioStage]:
        if scenario_slug and stage is not None:
            scenario = self.scenario_repo.get(scenario_slug)
            if scenario is None:
                raise ValueError(f"场景不存在: {scenario_slug}")
            matched = [s for s in scenario.stages if s.stage == stage]
            if not matched:
                raise ValueError(f"场景 {scenario_slug} 不存在阶段 {stage}")
            return scenario, matched[0]

        if scenario_slug:
            scenario = self.scenario_repo.get(scenario_slug)
            if scenario is None:
                raise ValueError(f"场景不存在: {scenario_slug}")
            progress = self.progress_repo.get(email, scenario_slug)
            current = progress.current_stage if progress and not progress.completed else 1
            matched = [s for s in scenario.stages if s.stage == current]
            if not matched and scenario.stages:
                matched = [scenario.stages[0]]
            if not matched:
                raise ValueError(f"场景 {scenario_slug} 没有可用阶段")
            return scenario, matched[0]

        return self._auto_select(email)

    def _auto_select(self, email: str) -> tuple[Scenario, ScenarioStage]:
        all_progress = self.progress_repo.get_current(email)
        scenarios_with_stages = []
        for summary in self.scenario_repo.list(enabled_only=True):
            scenario = self.scenario_repo.get(summary.slug)
            if scenario and scenario.stages:
                scenarios_with_stages.append(scenario)

        if not scenarios_with_stages:
            raise ValueError("没有可用的场景（需要至少一个启用的场景且有阶段）")

        progress_map = {p.scenario_slug: p for p in all_progress}

        for scenario in scenarios_with_stages:
            progress = progress_map.get(scenario.slug)
            if progress is None:
                return scenario, scenario.stages[0]
            if not progress.completed:
                matched = [s for s in scenario.stages if s.stage == progress.current_stage]
                if matched:
                    return scenario, matched[0]

        oldest = min(
            (p for p in all_progress if p.completed),
            key=lambda p: p.last_sent_at or "",
            default=None,
        )
        if oldest:
            self.progress_repo.reset(email, oldest.scenario_slug)
            scenario = next((s for s in scenarios_with_stages if s.slug == oldest.scenario_slug), None)
            if scenario and scenario.stages:
                return scenario, scenario.stages[0]

        first = scenarios_with_stages[0]
        return first, first.stages[0]

    def generate_email(
        self,
        email: str,
        *,
        scenario_slug: str | None = None,
        stage: int | None = None,
    ) -> GeneratedEmail:
        scenario, scenario_stage = self.select_scenario_stage(
            email, scenario_slug=scenario_slug, stage=stage,
        )

        existing = self.phrase_repo.active_phrases()
        phrase_templates = self.phrase_repo.list(scenario.category)
        if not phrase_templates:
            phrase_templates = self.phrase_repo.list()
        match_phrase = generate_match_phrase(scenario.category, phrase_templates, existing)

        user_prompt_full = (
            scenario_stage.user_prompt
            + "\n\n"
            + _MATCH_PHRASE_INSTRUCTION.replace("{match_phrase}", match_phrase)
        )

        raw = self.llm.generate(
            scenario_stage.system_prompt,
            user_prompt_full,
            temperature=float(scenario_stage.constraints.get("temperature", 0.8)),
            max_tokens=int(scenario_stage.constraints.get("max_tokens", 1500)),
        )

        if not raw or not raw.strip():
            raise RuntimeError(
                "LLM 返回内容为空：推理类模型（如 deepseek-flash/deepseek-reasoner）会占用 "
                "max_tokens 输出推理过程，若推理耗尽全部预算就没有余量生成正文了。"
                "请调大该场景阶段的 max_tokens，或改用非推理模型（如 deepseek-chat）"
            )

        rendered = parse_llm_output(raw, match_phrase)

        model_name = getattr(self.llm, "model", "")

        return GeneratedEmail(
            scenario_slug=scenario.slug,
            stage=scenario_stage.stage,
            match_phrase=match_phrase,
            subject=rendered.subject,
            body=rendered.body,
            llm_provider=type(self.llm).__name__,
            llm_model=str(model_name),
            prompt_used=user_prompt_full[:2000],
        )

    def advance_after_send(self, email: str, scenario_slug: str, *, stage: int) -> None:
        scenario = self.scenario_repo.get(scenario_slug)
        max_stage = max(s.stage for s in scenario.stages) if scenario and scenario.stages else stage
        self.progress_repo.advance(email, scenario_slug, current_stage=stage, max_stage=max_stage)
