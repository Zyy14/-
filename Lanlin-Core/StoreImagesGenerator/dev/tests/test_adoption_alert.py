"""确认选套时的模特采用计数 + 飞书阈值报警（app._record_adoption_and_alert）。

覆盖：
- 只对属于库存池的 model_ref 计数；用户上传/AI 现生成（不在池）不计。
- 一套内跨页去重后各 +1。
- 某性别池可用比例跌破 20% 时报飞书一次；持续低于不重复报；回升后重置。
- 采用计数 / 报警文件全程隔离到 tmp，飞书用 monkeypatch 拦截不真发。
"""
from __future__ import annotations

import pytest

import app as appmod
import core.model_usage as mu
import core.prompt_builder as pb


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """隔离采用计数文件 + 拦截飞书发送 + 固定库存池。"""
    monkeypatch.setattr(mu, "_path", lambda: tmp_path / "model_usage.json")
    sent: list[str] = []
    monkeypatch.setattr("core.feishu_notify.send", lambda text: sent.append(text) or True)
    # 固定库存池：female 5 张、male 5 张（绕开真实 assets 扫描）。
    female = [f"/pool/female_{i:02d}.png" for i in range(5)]
    male = [f"/pool/male_{i:02d}.png" for i in range(5)]

    def _fake_model_refs(gender="female"):
        return list(female) if gender == "female" else list(male)

    monkeypatch.setattr(pb, "_model_refs", _fake_model_refs)
    return {"sent": sent, "female": female, "male": male}


def _matched(*model_refs):
    """造 matched 列表：每项带 recompose_meta.model_ref。"""
    return [{"recompose_meta": {"model_ref": r}} for r in model_refs]


def test_only_stock_refs_counted(isolated):
    female = isolated["female"]
    # 3 页库存 + 1 页用户上传（不在池）。
    m = _matched(female[0], female[1], female[2], "/uploads/user_face.png")
    appmod._record_adoption_and_alert(m)
    data_counts = {r for r in [female[0], female[1], female[2]]}
    for r in data_counts:
        # 采用一次不至耗尽，但应已计数（再采用两次即进 exhausted）。
        appmod._record_adoption_and_alert(_matched(r))
        appmod._record_adoption_and_alert(_matched(r))
    exhausted = mu.exhausted_refs()
    assert data_counts <= exhausted
    assert "/uploads/user_face.png" not in exhausted  # 非库存不计


def test_dedup_within_set(isolated):
    female = isolated["female"]
    # 同一 ref 出现在多页，只 +1。采用两套后仍只有 2 次。
    appmod._record_adoption_and_alert(_matched(female[0], female[0], female[0]))
    appmod._record_adoption_and_alert(_matched(female[0], female[0]))
    assert female[0] not in mu.exhausted_refs()  # 才 2 次
    appmod._record_adoption_and_alert(_matched(female[0]))
    assert female[0] in mu.exhausted_refs()  # 第 3 次耗尽


def test_alert_fires_once_below_threshold(isolated):
    female = isolated["female"]
    sent = isolated["sent"]
    # female 池 5 张，耗尽 4 张 → 可用 1/5 = 20%？不，1/5=0.2 不 <0.2。耗尽 5 张→0%。
    # 让 4 张各采用 3 次耗尽 → 可用 1/5=20% 不触发；再耗尽第 5 张 → 0% 触发。
    for r in female[:4]:
        for _ in range(3):
            appmod._record_adoption_and_alert(_matched(r))
    assert sent == []  # 20% 不算低于 20%
    for _ in range(3):
        appmod._record_adoption_and_alert(_matched(female[4]))
    assert len(sent) == 1  # 0% 跌破，报一次
    assert "female" in sent[0]
    # 再采用（仍 0%）不重复报。
    appmod._record_adoption_and_alert(_matched(female[0]))
    assert len(sent) == 1
