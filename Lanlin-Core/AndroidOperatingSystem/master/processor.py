"""
人员数据处理：遍历文件夹、OCR 识别、合并结果
"""

import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from dateutil.relativedelta import relativedelta

from blacklist import Blacklist
from ocr_client import OcrClient, ImageType

logger = logging.getLogger(__name__)

# 解压残留 / 系统目录，一律跳过
SKIP_DIR_NAMES = {"__MACOSX", ".DS_Store"}


# ------------------------------------------------------------------ #
#  数据结构
# ------------------------------------------------------------------ #

@dataclass
class PersonData:
    """一个人的完整 OCR 数据"""
    folder_name: str                     # 文件夹名
    source_dir: str                      # 来源目录（如 "料子资源" / "8月第一批"）
    folder_path: str                     # 完整路径

    # 身份证 — 正面
    name: str = ""
    gender: str = ""
    birth_date: str = ""
    address: str = ""
    id_number: str = ""

    # 身份证 — 背面
    issue_authority: str = ""
    valid_period: str = ""

    # 营业执照
    credit_code: str = ""
    company_name: str = ""
    company_address: str = ""
    legal_person: str = ""               # 法定代表人（执照 OCR）

    # 压缩
    zip_name: str = ""                   # 压缩包文件名

    # 元数据
    is_expired: Optional[bool] = None
    is_near_expiry: Optional[bool] = None
    valid_period_start: str = ""
    valid_period_end: str = ""
    anomaly: str = ""
    image_count: int = 0
    unknown_images: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ #
#  有效期解析
# ------------------------------------------------------------------ #

def parse_valid_period(valid_str: str) -> tuple:
    """
    解析身份证有效期限字符串。
    返回: (有效期起, 有效期止, 是否过期, 是否临近过期6个月)

    常见格式：
    - "2020.01.01-2040.01.01"
    - "2020.01.01-长期"
    - "20200101-20400101"
    """
    start_str, end_str = "", ""
    is_expired = None
    is_near_expiry = None

    if not valid_str or not valid_str.strip():
        return start_str, end_str, is_expired, is_near_expiry

    valid_str = valid_str.strip()

    # 分割起止日期
    sep = "-" if "-" in valid_str else "至"
    parts = valid_str.rsplit(sep, 1)
    start_str = parts[0].strip().replace(".", "-").replace("/", "-")

    if len(parts) > 1:
        end_str = parts[1].strip().replace(".", "-").replace("/", "-")
    else:
        end_str = parts[0].strip()

    # "长期" / "永久" 表示永久有效
    if "长期" in end_str or "永久" in end_str:
        return start_str, "长期", False, False

    # 尝试解析结束日期
    today = date.today()
    six_months_later = today + relativedelta(months=6)

    for fmt in ("%Y-%m-%d", "%Y%m%d", "%Y.%m.%d", "%Y/%m/%d"):
        try:
            end_dt = datetime.strptime(end_str, fmt).date()
            is_expired = end_dt < today
            is_near_expiry = not is_expired and end_dt <= six_months_later
            break
        except ValueError:
            continue

    # end_str 解析失败，尝试直接用 8 位数字
    if is_expired is None:
        digits = ''.join(c for c in end_str if c.isdigit())
        if len(digits) == 8:
            try:
                end_dt = datetime.strptime(digits, "%Y%m%d").date()
                is_expired = end_dt < today
                is_near_expiry = not is_expired and end_dt <= six_months_later
            except ValueError:
                pass

    return start_str, end_str, is_expired, is_near_expiry


# ------------------------------------------------------------------ #
#  目录工具
# ------------------------------------------------------------------ #

def _is_skipped_dir(name: str) -> bool:
    return name.startswith(".") or name in SKIP_DIR_NAMES


def _has_images(folder: Path, extensions: set[str]) -> bool:
    """文件夹下（忽略 __MACOSX）是否存在图片（递归）"""
    for f in folder.rglob("*"):
        if not f.is_file():
            continue
        if any(_is_skipped_dir(p) for p in f.parts):
            continue
        if f.suffix.lower() in extensions:
            return True
    return False


def _has_images_at_root(folder: Path, extensions: set[str]) -> bool:
    """仅检查文件夹根目录是否有图片（不递归）"""
    for f in folder.iterdir():
        if f.is_file() and not f.name.startswith(".") and f.suffix.lower() in extensions:
            return True
    return False


def _meaningful_subdirs(folder: Path) -> list[Path]:
    return sorted(
        d for d in folder.iterdir()
        if d.is_dir() and not _is_skipped_dir(d.name)
    )


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".heic", ".webp"}


def discover_person_dirs(root: Path) -> list[tuple[Path, str]]:
    """
    发现人员文件夹（支持多层批次嵌套）。

    - 根目录有图片，或没有任何业务子目录 → 人员文件夹（含空文件夹）
    - 根目录无图片但有业务子目录 → 批次文件夹，继续向下展开
    - 忽略 __MACOSX / 隐藏目录

    例：
      料子资源/张三/
      料子资源/8月第一批/张三/
      料子资源/8月第二批次料子/50套/张三/

    返回: [(人员路径, 来源标签), ...]
    """
    entries: list[tuple[Path, str]] = []

    def walk(folder: Path, label: str) -> None:
        root_imgs = _has_images_at_root(folder, IMAGE_EXTENSIONS)
        subdirs = _meaningful_subdirs(folder)

        if root_imgs or not subdirs:
            # 本层有图，或空文件夹 / 无业务子目录 → 人员
            entries.append((folder, label))
            return

        # 本层无图、有子目录 → 批次，继续向下
        logger.info("  发现批次目录: %s（%d 个子文件夹）", folder.name, len(subdirs))
        batch_label = folder.name
        for child in subdirs:
            if _is_skipped_dir(child.name):
                continue
            child_imgs = _has_images_at_root(child, IMAGE_EXTENSIONS)
            child_subs = _meaningful_subdirs(child)
            if child_imgs or not child_subs:
                entries.append((child, batch_label))
            else:
                # 再嵌套一层批次（如 8月第二批次/50套/人员）
                walk(child, child.name)

    # 从 root 的直接子项开始（root 本身是「料子资源」容器，不当人员）
    for child in sorted(root.iterdir()):
        if not child.is_dir() or _is_skipped_dir(child.name):
            continue
        walk(child, root.name)

    return entries


class PersonProcessor:
    """遍历人员文件夹，处理每个人的所有图片"""

    IMAGE_EXTENSIONS = IMAGE_EXTENSIONS
    # 身份证正反面 + 营业执照，至少 3 张才值得跑 OCR
    MIN_DOC_IMAGES = 3

    def __init__(self, ocr_client: OcrClient, blacklist: Blacklist | None = None):
        self.ocr = ocr_client
        self.blacklist = blacklist

    def process_all(self, base_dir: str, data_dirs: list[str] | None = None) -> list[PersonData]:
        """遍历人员目录，处理所有人员。

        默认扫描 base_dir/料子资源/。
        支持两种布局：
        - 扁平：料子资源/张三/（直接是人员文件夹）
        - 批次：料子资源/8月第一批/张三/（子目录是批次，再下一级是人员）
        """
        base = Path(base_dir)
        results = []

        if data_dirs is None:
            data_dirs = ["料子资源"]

        for subdir_name in data_dirs:
            subdir = base / subdir_name
            if not subdir.is_dir():
                logger.warning("目录不存在: %s", subdir)
                continue

            person_entries = discover_person_dirs(subdir)
            logger.info("===== 处理目录: %s（发现 %d 个人员文件夹）=====",
                        subdir_name, len(person_entries))

            for person_dir, source_label in person_entries:
                logger.info("--- 处理人员: [%s] %s ---", source_label, person_dir.name)
                try:
                    data = self.process_person(person_dir, source_label)
                    results.append(data)
                except Exception as e:
                    logger.error("处理 %s 失败: %s", person_dir.name, e, exc_info=True)
                    results.append(PersonData(
                        folder_name=person_dir.name,
                        source_dir=source_label,
                        folder_path=str(person_dir),
                        anomaly=f"处理异常: {e}",
                    ))

        return results

    def process_person(self, person_dir: Path, source_dir: str) -> PersonData:
        """处理一个人的所有图片（含子文件夹递归，忽略 __MACOSX）"""
        data = PersonData(
            folder_name=person_dir.name,
            source_dir=source_dir,
            folder_path=str(person_dir),
        )

        # 1. 收集所有图片（跳过 __MACOSX）
        images = self._collect_images(person_dir)
        data.image_count = len(images)
        logger.info("  图片: %d 张", len(images))

        # 空文件夹
        if not images:
            data.anomaly = "空文件夹：未找到任何图片"
            return data

        # 数量不足：直接标记，跳过 OCR 省额度
        if len(images) < self.MIN_DOC_IMAGES:
            data.anomaly = (
                f"料子不全（仅{len(images)}张图片，"
                f"至少需要身份证正反面+营业执照共{self.MIN_DOC_IMAGES}张）"
            )
            logger.warning("  ⚠ %s", data.anomaly)
            return data

        # 2. 先免费预分类，证件图优先；三件套齐了就停，自拍不再耗专用 API
        front_results = []   # (path, result)
        back_results = []
        biz_results = []
        unknown_paths = []
        skipped_extra = 0

        classified: list[tuple[str, bytes, ImageType]] = []
        for img_path in images:
            try:
                image_data, img_type = self.ocr.preprocess_and_classify(img_path)
            except Exception as e:
                logger.warning("  预处理/预分类失败 %s: %s", Path(img_path).name, e)
                unknown_paths.append(img_path)
                continue
            classified.append((img_path, image_data, img_type))

        type_priority = {
            ImageType.BUSINESS_LICENSE: 0,
            ImageType.IDCARD_FRONT: 1,
            ImageType.IDCARD_BACK: 2,
            ImageType.UNKNOWN: 3,
        }
        classified.sort(key=lambda x: type_priority.get(x[2], 9))

        def _docs_complete() -> bool:
            has_front = any(r.get("name") for _, r in front_results)
            has_back = any(r.get("valid_period") for _, r in back_results)
            has_biz = any(r.get("credit_code") for _, r in biz_results)
            return has_front and has_back and has_biz

        for img_path, image_data, guessed in classified:
            if _docs_complete():
                # 证件已齐，剩余多半是自拍/无关图，不再调专用 API
                skipped_extra += 1
                unknown_paths.append(img_path)
                continue

            # 预分类为未知时：仅在仍缺证件才走兜底；已像自拍则先专用失败再兜底
            allow_fallback = True
            if guessed == ImageType.UNKNOWN:
                # 未知图仍尝试兜底（可能是拍糊的证件）
                allow_fallback = True

            img_type, result = self.ocr.extract_as(
                image_data, guessed, allow_fallback=allow_fallback
            )

            if img_type == ImageType.IDCARD_FRONT and result.get("success"):
                front_results.append((img_path, result))
                logger.info("  ✓ 身份证正面: %s", result.get("name", "?"))
            elif img_type == ImageType.IDCARD_BACK and result.get("success"):
                back_results.append((img_path, result))
                logger.info("  ✓ 身份证背面: %s", result.get("valid_period", "?"))
            elif img_type == ImageType.BUSINESS_LICENSE and result.get("success"):
                biz_results.append((img_path, result))
                logger.info("  ✓ 营业执照: %s", result.get("company_name", "?"))
            else:
                unknown_paths.append(img_path)
                logger.info("  ✗ 未识别: %s (%s)", Path(img_path).name, result.get("error", "?"))

        data.unknown_images = unknown_paths

        logger.info(
            "  分类: 正面×%d 背面×%d 营业执照×%d 未识别/跳过×%d（其中证件齐全后跳过 %d）",
            len(front_results), len(back_results),
            len(biz_results), len(unknown_paths), skipped_extra,
        )

        # 3. 填充数据：多张同类型时取字段最完整的一条
        if front_results:
            _, best = self._pick_best(
                front_results, ("name", "id_number", "address", "gender", "birth_date")
            )
            data.name = best.get("name", "")
            data.gender = best.get("gender", "")
            data.birth_date = best.get("birth_date", "")
            data.address = best.get("address", "")
            data.id_number = best.get("id_number", "")

        if back_results:
            _, best = self._pick_best(
                back_results, ("valid_period", "issue_authority")
            )
            data.issue_authority = best.get("issue_authority", "")
            data.valid_period = best.get("valid_period", "")

        if biz_results:
            _, best = self._pick_best(
                biz_results,
                ("credit_code", "company_name", "company_address", "legal_person"),
            )
            data.credit_code = best.get("credit_code", "")
            data.company_name = best.get("company_name", "")
            data.company_address = best.get("company_address", "")
            data.legal_person = best.get("legal_person", "")

        # 4. 查重（历史+本批）+ 缺件异常
        data.anomaly = self._check_anomalies(person_dir, data)

        # 5. 解析有效期
        if data.valid_period:
            ss, es, expired, near = parse_valid_period(data.valid_period)
            data.valid_period_start = ss
            data.valid_period_end = es
            data.is_expired = expired
            data.is_near_expiry = near

        return data

    @staticmethod
    def _pick_best(results: list[tuple], fields: tuple) -> tuple:
        """从同类型多条识别结果中选字段最完整的一条"""
        def score(item):
            _, r = item
            return sum(1 for f in fields if r.get(f))
        return max(results, key=score)

    def _collect_images(self, folder: Path) -> list[str]:
        """递归收集文件夹下所有图片路径（忽略 __MACOSX 等）"""
        images = []
        for f in folder.rglob("*"):
            if not f.is_file():
                continue
            # 路径中任一目录名命中跳过列表则忽略
            if any(_is_skipped_dir(part) for part in f.relative_to(folder).parts[:-1]):
                continue
            if f.name.startswith("."):
                continue
            if f.suffix.lower() in self.IMAGE_EXTENSIONS:
                images.append(str(f))
        # 根目录优先，子文件夹靠后
        images.sort(key=lambda p: (Path(p).parent != folder, p))
        return images

    def _check_anomalies(self, person_dir: Path, data: PersonData) -> str:
        """汇总异常：查重（先比后登）+ 法人核对 + 缺件。自拍未识别不单独拦可用。"""
        parts = []

        # 历史 + 本批查重：先对比，再登记到本批索引
        if self.blacklist and self.blacklist.loaded:
            bl_reasons = self.blacklist.check_and_register(data)
            for reason in bl_reasons:
                parts.append(reason)
                logger.warning("  ⚠ %s", reason)

        # 法人 vs 身份证姓名
        if data.name and data.legal_person:
            if _names_match(data.name, data.legal_person):
                logger.info("  ✓ 法人与身份证姓名一致: %s", data.name)
            else:
                msg = (
                    f"法人与身份证姓名不符: 身份证[{data.name}] / 法人[{data.legal_person}]"
                )
                parts.append(msg)
                logger.warning("  ⚠ %s", msg)
        elif data.credit_code and data.name and not data.legal_person:
            logger.info("  ℹ 营业执照未识别到法定代表人，跳过姓名核对")

        # 缺件：正 / 反 / 执照 分别报
        missing = []
        if not data.name:
            missing.append("身份证正面")
        if not data.valid_period:
            missing.append("身份证背面")
        if not data.credit_code:
            missing.append("营业执照")
        if missing:
            parts.append("料子不全：缺少" + "、".join(missing))

        # 业务子文件夹仅日志提示（__MACOSX 已忽略）
        subdirs = _meaningful_subdirs(person_dir)
        if subdirs and data.name:
            subdir_names = ", ".join(d.name for d in subdirs)
            logger.info("  ℹ 含子文件夹: %s (已自动合并处理)", subdir_names)

        # 自拍等未识别图：仅在仍缺证件时附带说明
        if data.unknown_images and missing:
            parts.append(f"另有{len(data.unknown_images)}张图片未识别（可能为自拍）")
        elif data.unknown_images:
            logger.info(
                "  ℹ %d 张未识别图片（证件已齐全，视为自拍/无关图，不影响可用性）",
                len(data.unknown_images),
            )

        return "; ".join(parts)


def _names_match(a: str, b: str) -> bool:
    """姓名比对：去空白后全等（法人名与身份证名）"""
    na = re.sub(r"\s+", "", (a or "").strip())
    nb = re.sub(r"\s+", "", (b or "").strip())
    return bool(na and nb and na == nb)
