"""引擎共享输入：Canvas（画布尺寸）+ ProjectInput（黑板 shared 段）。

两者都是 frozen dataclass——一次构造、构造即校验、之后只读，任何 step handler
都不该改写 shared。字段名对齐主工具命名（project_name / app_desc / slogan /
screenshots / canvas），让后续 handler / 模板迁移时无需再翻译一层。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Canvas:
    """上架画布尺寸（像素），w/h/tiles 构造即校验为正整数。

    - w：**单格**宽。语义不变——分格出图时一格就是一张上架图，下游按 w 排版。
    - h：画布高（分格不改高）。
    - tiles：横向分几格，缺省 1（不分格）。
    - full_w：派生属性 = w * tiles，即整幅宽。刻意不做存储字段，免得
      「w 与 full_w 谁说了算」出第二真源。tiles 缺省 1 时 full_w == w，
      不写 tiles 的模板逐像素零漂移。
    """

    w: int
    h: int
    tiles: int = 1

    def __post_init__(self) -> None:
        for name in ("w", "h", "tiles"):
            v = getattr(self, name)
            if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
                raise ValueError(f"Canvas.{name} 必须为正整数，得到 {v!r}")

    @property
    def full_w(self) -> int:
        """整幅宽（像素）= 单格宽 * 格数。"""
        return self.w * self.tiles


@dataclass(frozen=True)
class ProjectInput:
    """黑板上的只读共享输入（一次项目跑图的全部业务事实）。

    - project_name：项目/App 名，非空字符串
    - app_desc：App 描述，非空字符串
    - slogan：主标语，非空字符串（单串、始终保留——全局文案回落）
    - screenshots：截图路径元组，至少一张、每项非空字符串
    - slogans：与 screenshots 平行的每张文案元组，可空（默认 ()，行为同现在）；
      非空时每项须非空字符串。语义：slogans[i] = 第 i 张截图对应的文案。
    - canvas：目标画布尺寸

    构造即校验：缺字段由 dataclass 报 TypeError；类型/空值错在此当场抛 ValueError。
    """

    project_name: str
    app_desc: str
    slogan: str
    screenshots: tuple[str, ...]
    canvas: Canvas
    slogans: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("project_name", "app_desc", "slogan"):
            v = getattr(self, name)
            if not isinstance(v, str) or not v.strip():
                raise ValueError(f"ProjectInput.{name} 必须为非空字符串，得到 {v!r}")

        slogans = self.slogans
        if not isinstance(slogans, tuple):
            raise ValueError(
                f"ProjectInput.slogans 必须为 tuple[str,...]（可空），得到 {slogans!r}"
            )
        for i, s in enumerate(slogans):
            if not isinstance(s, str) or not s.strip():
                raise ValueError(
                    f"ProjectInput.slogans[{i}] 必须为非空字符串，得到 {s!r}"
                )

        shots = self.screenshots
        if not isinstance(shots, tuple) or not shots:
            raise ValueError(
                f"ProjectInput.screenshots 必须为非空 tuple[str,...]，得到 {shots!r}"
            )
        for i, s in enumerate(shots):
            if not isinstance(s, str) or not s.strip():
                raise ValueError(
                    f"ProjectInput.screenshots[{i}] 必须为非空字符串，得到 {s!r}"
                )

        if not isinstance(self.canvas, Canvas):
            raise ValueError(
                f"ProjectInput.canvas 必须为 Canvas 实例，得到 {type(self.canvas).__name__}"
            )
