"""将 App 自然语言描述转换为可拍摄的视觉场景 prompt。"""
from __future__ import annotations

import json
import random
from typing import Any

import httpx

from config.settings import Settings
from utils.logger import logger

_SYSTEM_PROMPT = """\
你是视觉场景设计专家。根据 App 功能描述，生成适合真人拍摄的美女图场景。

要求：
1. 每个场景描述一个年轻女性在该 App 所属生活方式场景中的真实画面
2. 人物必须是画面主体，构图以人物为中心（半身或全身），禁止无人场景（如俯拍桌面、纯静物）
3. 可包含与场景相关的实体道具（饮品、书本、耳机、购物袋等），道具作为人物的配件出现
4. 描述背景环境和光线氛围
5. 场景之间要有明确差异（构图、道具、氛围）
6. prompt 使用英文，风格适合 AI 图片生成
7. 不要包含人物表情和姿态描述（base prompt 已包含）
8. 每条 prompt 控制在 30-60 个英文单词

禁止事项（严格遵守）：
- 禁止出现手机、平板、电脑屏幕等电子设备
- 禁止出现任何 App 界面、UI 截图、屏幕内容
- 场景应体现 App 对应的生活方式/情绪，而非"正在使用 App"的动作

输出严格 JSON 格式，无其他文字：
{
  "scenes": [
    {
      "name": "场景中文名称",
      "prompt": "英文视觉场景描述",
      "rationale": "为什么选这个场景（中文）"
    }
  ]
}
"""


class AppSceneGenerator:
    """调用 Gemini 将 App 描述转换为多个视觉场景。"""

    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.STYLE_ANALYZER_API_BASE.rstrip("/")
        self._api_key = settings.STYLE_ANALYZER_API_KEY or settings.IMAGE_API_KEY
        self._model = settings.STYLE_ANALYZER_MODEL

    def generate_scenes(
        self, app_description: str, num_scenes: int = 3
    ) -> list[dict[str, str]]:
        """
        将 App 描述转换为视觉场景列表。

        返回:
            [{"scene_id": "scene_001", "name": "...", "prompt": "...", "rationale": "..."}]
        """
        user_prompt = (
            f"以下是一个 App 的功能描述，请生成 {num_scenes} 个不同的视觉场景：\n\n"
            f"{app_description}"
        )

        url = f"{self._base_url}/v1beta/models/{self._model}:generateContent"
        body: dict[str, Any] = {
            "contents": [
                {"role": "user", "parts": [{"text": f"{_SYSTEM_PROMPT}\n\n{user_prompt}"}]}
            ],
            "generationConfig": {
                "temperature": 1.0,
                "responseMimeType": "application/json",
            },
        }

        logger.info(
            f"[app_scene_generator] model={self._model}, "
            f"num_scenes={num_scenes}, app_desc={app_description[:80]}"
        )

        headers = {"Authorization": f"Bearer {self._api_key}"}
        params = {"key": self._api_key}

        try:
            with httpx.Client(timeout=httpx.Timeout(60.0)) as client:
                resp = client.post(url, headers=headers, params=params, json=body)
        except httpx.TimeoutException:
            raise RuntimeError("Gemini 场景生成超时") from None
        except httpx.ConnectError:
            raise RuntimeError(f"无法连接到 {self._base_url}") from None

        if resp.status_code != 200:
            raise RuntimeError(
                f"API 返回错误 (HTTP {resp.status_code}): {resp.text[:300]}"
            )

        data = resp.json()
        text = self._extract_text(data)
        if not text:
            raise RuntimeError(f"响应中无文本: {str(data)[:500]}")

        scenes = self._parse_scenes(text)
        if not scenes:
            raise RuntimeError(f"无法解析场景: {text[:500]}")

        # 添加 scene_id
        for i, scene in enumerate(scenes, start=1):
            scene["scene_id"] = f"scene_{i:03d}"

        logger.info(
            f"[app_scene_generator] 生成 {len(scenes)} 个场景: "
            f"{[s['name'] for s in scenes]}"
        )
        return scenes

    def pick_random_scene(
        self, app_description: str, num_scenes: int = 3
    ) -> tuple[list[dict[str, str]], dict[str, str]]:
        """
        生成候选场景并随机选择一个。

        返回:
            (all_scenes, selected_scene)
        """
        scenes = self.generate_scenes(app_description, num_scenes)
        selected = random.choice(scenes)
        logger.info(f"[app_scene_generator] 随机选择场景: {selected['name']}")
        return scenes, selected

    @staticmethod
    def _extract_text(data: dict[str, Any]) -> str:
        try:
            parts = data["candidates"][0]["content"]["parts"]
            for part in parts:
                if isinstance(part, dict) and "text" in part:
                    t = part["text"]
                    if isinstance(t, str) and t.strip():
                        return t.strip()
        except (KeyError, IndexError, TypeError):
            pass
        return ""

    @staticmethod
    def _parse_scenes(text: str) -> list[dict[str, str]]:
        """从 LLM 返回的文本中解析场景列表。"""
        # 尝试直接解析 JSON
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict) and "scenes" in parsed:
                return parsed["scenes"]
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            pass

        # 尝试从 markdown code block 中提取
        import re

        match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group(1))
                if isinstance(parsed, dict) and "scenes" in parsed:
                    return parsed["scenes"]
                if isinstance(parsed, list):
                    return parsed
            except json.JSONDecodeError:
                pass

        return []


def get_app_scene_generator(settings: Settings) -> AppSceneGenerator:
    return AppSceneGenerator(settings)
