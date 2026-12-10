#!/usr/bin/env python3
"""logo_bridge 单元测试：mock 图片生成器，不调用真实模型、不接触飞书。

覆盖 plan logo-02 验收：
- 成功：退出码 0，events.jsonl 含 job_started/item_started/stage/item_completed/job_completed，
  result.json 可解析、每项映射到正确的 (project_id, variant)。
- Logo 阶段失败：该 item logo_status=failed 且 error.retryable 正确，不阻塞其它 item。
- 启动图阶段失败：logo 成功但 splash 失败，splash_status=failed，不阻塞其它 item。
- 非法 schema：退出码 2，写出结构化 invalid_request result。
- 重复 App 名：同名不同 (project_id, variant) 互不覆盖、各自独立产物。
- 重复 (project_id, variant)：schema 校验直接拒绝。
- manifest / 事件格式：字段与 schema_version 齐备。

运行（chatgpt-image venv）：
    .venv/bin/python -m unittest tests.test_logo_bridge -v
    或
    .venv/bin/python tests/test_logo_bridge.py
"""
from __future__ import annotations

import io
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from PIL import Image as PILImage

import logo_bridge

# logo_workflow.py 被同名数据目录 logo_workflow/ 遮蔽，按文件路径显式加载（同 bridge）。
lw = logo_bridge._load_logo_workflow()


# ──────────────────────────────────────────────────────────────────────────
# Mock 图片生成器
# ──────────────────────────────────────────────────────────────────────────

def _png_bytes(color=(120, 160, 200), size=(1024, 1024)) -> bytes:
    """生成一张纯色 PNG bytes，供 mock 返回。"""
    buf = io.BytesIO()
    PILImage.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


class _MockResult:
    def __init__(self, image_bytes: bytes) -> None:
        self._b = image_bytes

    @property
    def image_bytes(self) -> bytes:
        return self._b


class FakeImageGenerator:
    """替换 logo_workflow.ImageGenerator：按 prompt 内容决定成功 / 失败。

    - prompt 含 "FAIL_LOGO" 且尺寸是方形（1024x1024 logo）→ 抛错模拟 Logo 失败。
    - prompt 是竖屏启动图（size=1125x2436）且被标记为失败 → 抛错模拟启动图失败。
    - 其余返回对应尺寸纯色 PNG。
    """

    # 类级开关：让测试控制 splash 是否失败（避免依赖 prompt 文本）
    fail_splash = False

    def __init__(self, *args, **kwargs) -> None:
        pass

    def generate(self, prompt, *, size=None, n=1, provider=None,
                 reference_image=None, reference_images=None):
        is_splash = size == "1125x2436"
        if is_splash:
            if FakeImageGenerator.fail_splash:
                raise RuntimeError("mock splash provider error")
            return _MockResult(_png_bytes(color=(30, 40, 60), size=(1125, 2436)))
        # logo
        if "FAIL_LOGO" in (prompt or ""):
            raise RuntimeError("mock logo provider error")
        return _MockResult(_png_bytes())


# ──────────────────────────────────────────────────────────────────────────
# 测试基类：patch ImageGenerator，隔离飞书
# ──────────────────────────────────────────────────────────────────────────

class BridgeTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        # patch 模块级 ImageGenerator（logo_workflow 内实例化点全部走它）
        self._orig_gen = lw.ImageGenerator
        lw.ImageGenerator = FakeImageGenerator
        FakeImageGenerator.fail_splash = False
        # 硬隔离飞书：即便环境启用了飞书，也不允许 bridge 路径触发同步
        self._orig_feishu_enabled = lw._FEISHU_ENABLED
        lw._FEISHU_ENABLED = False
        # 测试不打真实 LLM：让 _call_llm_text 恒返回 None，_build_splash_prompt 走静态模板。
        # 只测 bridge 协议 / 流程，不测 prompt 质量，避免依赖网络 / API key、也更快。
        self._orig_llm = lw._call_llm_text
        lw._call_llm_text = lambda *a, **k: None
        # 失败重试里的 time.sleep 会拖慢测试（每张 6s），置空。
        self._orig_sleep = lw.time.sleep
        lw.time.sleep = lambda *a, **k: None

    def tearDown(self) -> None:
        lw.ImageGenerator = self._orig_gen
        lw._FEISHU_ENABLED = self._orig_feishu_enabled
        lw._call_llm_text = self._orig_llm
        lw.time.sleep = self._orig_sleep
        self._tmp.cleanup()

    # -- 辅助 --------------------------------------------------------------
    def _paths(self):
        return (
            self.tmp / "request.json",
            self.tmp / "events.jsonl",
            self.tmp / "result.json",
        )

    def _write_request(self, req: dict) -> Path:
        p = self.tmp / "request.json"
        p.write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
        return p

    def _run(self, req: dict):
        request_path, events_path, result_path = self._paths()
        self._write_request(req)
        code = logo_bridge.run(request_path, events_path, result_path)
        events = self._read_events(events_path)
        result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.is_file() else None
        return code, events, result

    def _read_events(self, events_path: Path) -> list[dict]:
        if not events_path.is_file():
            return []
        return [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def _base_item(self, project_id="proj_a", variant=1, app_name="AppA", **over):
        item = {
            "project_id": project_id,
            "variant": variant,
            "app_name": app_name,
            "theme": "cartoon",
            "mode": "direct",
        }
        item.update(over)
        return item

    def _base_request(self, items, job_id="job_test", **over):
        req = {
            "schema_version": "1.0",
            "job_id": job_id,
            "work_dir": str(self.tmp / "work"),
            "items": items,
        }
        req.update(over)
        return req


# ──────────────────────────────────────────────────────────────────────────
# 用例
# ──────────────────────────────────────────────────────────────────────────

class TestSuccess(BridgeTestBase):
    def test_success_logo_and_splash(self):
        req = self._base_request([
            self._base_item("proj_a", 1, "AppA"),
            self._base_item("proj_b", 2, "AppB"),
        ])
        code, events, result = self._run(req)

        self.assertEqual(code, logo_bridge.EXIT_OK)
        self.assertIsNotNone(result)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["schema_version"], "1.0")
        self.assertEqual(len(result["items"]), 2)

        # 每项映射到正确的 (project_id, variant) 且 logo/splash 成功
        by_key = {(it["project_id"], it["variant"]): it for it in result["items"]}
        self.assertIn(("proj_a", 1), by_key)
        self.assertIn(("proj_b", 2), by_key)
        for it in result["items"]:
            self.assertEqual(it["logo_status"], "success")
            self.assertEqual(it["splash_status"], "success")
            self.assertEqual(it["metadata"]["provider"], "openai_official")
            self.assertTrue(Path(it["logo_path"]).is_file())
            self.assertTrue(Path(it["splash_path"]).is_file())
            self.assertTrue(it["logo_prompt"])

        # 事件序列齐备
        types = [e["type"] for e in events]
        self.assertEqual(types[0], "job_started")
        self.assertEqual(types[-1], "job_completed")
        self.assertIn("item_started", types)
        self.assertIn("stage", types)
        self.assertIn("item_completed", types)
        # 每条事件带 schema_version / job_id / ts
        for e in events:
            self.assertEqual(e["schema_version"], "1.0")
            self.assertEqual(e["job_id"], "job_test")
            self.assertIn("ts", e)
        # stage 事件覆盖两个阶段
        stages = {e.get("stage") for e in events if e["type"] == "stage"}
        self.assertEqual(stages, {"logo_generating", "splash_generating"})

    def test_success_logo_only_when_splash_disabled(self):
        req = self._base_request([self._base_item("proj_a", 1, "AppA", splash=False)])
        code, events, result = self._run(req)
        self.assertEqual(code, logo_bridge.EXIT_OK)
        it = result["items"][0]
        self.assertEqual(it["logo_status"], "success")
        self.assertEqual(it["splash_status"], "skipped")
        self.assertNotIn("splash_path", it)

    def test_edit_mode_uses_reference_logo_and_new_instruction(self):
        source = self.tmp / "source.png"
        source.write_bytes(_png_bytes(color=(120, 30, 90)))
        req = self._base_request([self._base_item(
            "proj_edit", 2, "EditApp",
            mode="edit",
            source_variant=1,
            reference_logo_path=str(source),
            edit_instruction="Make the background mint green",
        )])
        code, events, result = self._run(req)
        self.assertEqual(code, logo_bridge.EXIT_OK)
        item = result["items"][0]
        self.assertEqual(item["logo_status"], "success")
        self.assertEqual(item["splash_status"], "success")
        self.assertEqual(item["metadata"]["source_variant"], 1)
        self.assertEqual(
            item["metadata"]["edit_instruction"],
            "Make the background mint green",
        )
        self.assertIn("Edit instruction: Make the background mint green", item["logo_prompt"])


class TestEditValidation(BridgeTestBase):
    def test_edit_mode_requires_reference_path(self):
        req = self._base_request([self._base_item("proj_edit", 2, "EditApp", mode="edit")])
        code, events, result = self._run(req)
        self.assertEqual(code, logo_bridge.EXIT_INVALID_REQUEST)
        self.assertEqual(result["status"], "invalid_request")
        self.assertIn("reference_logo_path", result["error"]["message"])


class TestLogoFailure(BridgeTestBase):
    def test_logo_failure_does_not_block_others(self):
        # 用 logo_requirement 注入 FAIL_LOGO，让 mock 在 logo 阶段抛错
        req = self._base_request([
            self._base_item("proj_fail", 1, "AppFail", logo_requirement="FAIL_LOGO please"),
            self._base_item("proj_ok", 1, "AppOk"),
        ])
        code, events, result = self._run(req)

        # 单项失败不改变整体退出码
        self.assertEqual(code, logo_bridge.EXIT_OK)
        by_key = {(it["project_id"], it["variant"]): it for it in result["items"]}

        failed = by_key[("proj_fail", 1)]
        self.assertEqual(failed["logo_status"], "failed")
        self.assertEqual(failed["error"]["code"], "logo_generation_failed")
        self.assertTrue(failed["error"]["retryable"])
        self.assertNotIn("logo_path", failed)

        ok = by_key[("proj_ok", 1)]
        self.assertEqual(ok["logo_status"], "success")
        self.assertEqual(ok["splash_status"], "success")


class TestSplashFailure(BridgeTestBase):
    def test_splash_failure_does_not_block_logo_or_others(self):
        FakeImageGenerator.fail_splash = True
        req = self._base_request([
            self._base_item("proj_a", 1, "AppA"),
            self._base_item("proj_b", 1, "AppB"),
        ])
        code, events, result = self._run(req)

        self.assertEqual(code, logo_bridge.EXIT_OK)
        for it in result["items"]:
            # logo 成功，splash 失败
            self.assertEqual(it["logo_status"], "success")
            self.assertEqual(it["splash_status"], "failed")
            self.assertEqual(it["error"]["code"], "splash_generation_failed")
            self.assertTrue(it["error"]["retryable"])
            self.assertTrue(Path(it["logo_path"]).is_file())


class TestInvalidSchema(BridgeTestBase):
    def test_missing_schema_version(self):
        req = self._base_request([self._base_item()])
        del req["schema_version"]
        code, events, result = self._run(req)
        self.assertEqual(code, logo_bridge.EXIT_INVALID_REQUEST)
        self.assertEqual(result["status"], "invalid_request")
        self.assertEqual(result["error"]["code"], "schema_invalid")
        self.assertFalse(result["error"]["retryable"])
        self.assertEqual(result["items"], [])

    def test_empty_items(self):
        req = self._base_request([])
        code, _events, result = self._run(req)
        self.assertEqual(code, logo_bridge.EXIT_INVALID_REQUEST)
        self.assertEqual(result["error"]["code"], "schema_invalid")

    def test_bad_variant(self):
        req = self._base_request([self._base_item(variant=0)])
        code, _events, result = self._run(req)
        self.assertEqual(code, logo_bridge.EXIT_INVALID_REQUEST)

    def test_bad_theme(self):
        req = self._base_request([self._base_item(theme="nope")])
        code, _events, result = self._run(req)
        self.assertEqual(code, logo_bridge.EXIT_INVALID_REQUEST)

    def test_duplicate_project_variant_rejected(self):
        req = self._base_request([
            self._base_item("proj_a", 1, "AppA"),
            self._base_item("proj_a", 1, "AppA-again"),
        ])
        code, _events, result = self._run(req)
        self.assertEqual(code, logo_bridge.EXIT_INVALID_REQUEST)
        self.assertEqual(result["error"]["code"], "schema_invalid")

    def test_malformed_json(self):
        request_path, events_path, result_path = self._paths()
        request_path.write_text("{not valid json", encoding="utf-8")
        code = logo_bridge.run(request_path, events_path, result_path)
        self.assertEqual(code, logo_bridge.EXIT_INVALID_REQUEST)
        result = json.loads(result_path.read_text(encoding="utf-8"))
        self.assertEqual(result["error"]["code"], "schema_invalid")


class TestDuplicateAppName(BridgeTestBase):
    def test_same_app_name_different_keys_no_mismatch(self):
        # 同名 App，但不同 (project_id, variant) → 各自独立目录，不错配、不覆盖
        req = self._base_request([
            self._base_item("proj_a", 1, "SameName"),
            self._base_item("proj_b", 1, "SameName"),
            self._base_item("proj_a", 2, "SameName"),
        ])
        code, _events, result = self._run(req)
        self.assertEqual(code, logo_bridge.EXIT_OK)
        self.assertEqual(len(result["items"]), 3)

        paths = [it["logo_path"] for it in result["items"]]
        # 三个 logo 落在三个不同目录，互不覆盖
        self.assertEqual(len(set(paths)), 3)
        for p in paths:
            self.assertTrue(Path(p).is_file())
        # 目录名由 project_id + variant 决定（不含 app_name）
        parents = {Path(p).parent.name for p in paths}
        self.assertEqual(parents, {"proj_a__v1", "proj_b__v1", "proj_a__v2"})


class TestNoOverwrite(BridgeTestBase):
    def test_existing_nonempty_item_dir_is_skipped(self):
        work = self.tmp / "work"
        conflict_dir = work / "proj_a__v1"
        conflict_dir.mkdir(parents=True)
        (conflict_dir / "existing.txt").write_text("pre-existing", encoding="utf-8")

        req = self._base_request([self._base_item("proj_a", 1, "AppA")])
        code, _events, result = self._run(req)
        self.assertEqual(code, logo_bridge.EXIT_OK)
        it = result["items"][0]
        self.assertEqual(it["logo_status"], "skipped")
        self.assertEqual(it["error"]["code"], "work_dir_conflict")
        # 原有文件未被破坏
        self.assertEqual((conflict_dir / "existing.txt").read_text(encoding="utf-8"), "pre-existing")


class TestNoFeishu(BridgeTestBase):
    def test_bridge_module_has_no_feishu_import(self):
        # bridge 不得导入或调用任何飞书模块 / 全局 _feishu 单例。
        # 用 AST 逐 import 语句检查（而非文本匹配，避免误伤 docstring 里的说明文字）。
        import ast

        src = (_ROOT / "logo_bridge.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        imported = set()
        name_refs = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imported.add(node.module)
            elif isinstance(node, ast.Name):
                name_refs.add(node.id)
            elif isinstance(node, ast.Attribute):
                name_refs.add(node.attr)

        self.assertFalse(
            any("feishu" in name for name in imported),
            f"bridge 不应 import 飞书模块，实际 imports: {sorted(imported)}",
        )
        # 代码标识符（Name / Attribute）里不得出现 _feishu 单例或 feishu_sync 调用。
        offenders = {n for n in name_refs if "feishu" in n.lower()}
        self.assertEqual(offenders, set(), f"bridge 代码引用了飞书标识符: {offenders}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
