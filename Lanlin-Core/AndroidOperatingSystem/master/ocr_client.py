"""
百度智能云 OCR API 客户端
支持：通用文字识别（预分类）、身份证识别（正/反面）、营业执照识别

流程：通用 OCR 预分类 → 确定图片类型 → 只调对应的专用 API
通用 OCR 50000次/天免费，大幅节省身份证/营业执照的月额度。
"""

import logging
import time
from enum import Enum, auto
from io import BytesIO
from typing import Optional

from PIL import Image
from aip import AipOcr

logger = logging.getLogger(__name__)


class ImageType(Enum):
    IDCARD_FRONT = auto()
    IDCARD_BACK = auto()
    BUSINESS_LICENSE = auto()
    UNKNOWN = auto()


class OcrClient:
    """百度 OCR API 封装"""

    MAX_FILE_SIZE = 8 * 1024 * 1024
    MAX_IMAGE_DIMENSION = 2048
    JPEG_QUALITY = 85

    # 预分类关键词
    FRONT_KW = ["姓名", "性别", "民族", "出生", "住址", "公民身份号码"]
    BACK_KW = ["签发机关", "有效期限", "居民身份证"]
    BIZ_KW = ["营业执照", "统一社会信用代码", "法定代表人",
              "注册资本", "成立日期", "经营范围", "登记机关"]

    def __init__(self, app_id: str, api_key: str, secret_key: str):
        self.client = AipOcr(app_id, api_key, secret_key)
        self.client.setConnectionTimeoutInMillis(10000)
        self.client.setSocketTimeoutInMillis(15000)

    # ------------------------------------------------------------------ #
    #  图片预处理
    # ------------------------------------------------------------------ #

    def preprocess_image(self, image_path: str) -> bytes:
        img = Image.open(image_path)
        if img.mode in ("RGBA", "P", "LA"):
            img = img.convert("RGB")

        w, h = img.size
        max_dim = max(w, h)
        if max_dim > self.MAX_IMAGE_DIMENSION:
            ratio = self.MAX_IMAGE_DIMENSION / max_dim
            img = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)

        buf = BytesIO()
        img.save(buf, format="JPEG", quality=self.JPEG_QUALITY)
        data = buf.getvalue()

        quality = self.JPEG_QUALITY
        while len(data) > self.MAX_FILE_SIZE and quality > 30:
            quality -= 15
            buf = BytesIO()
            img.save(buf, format="JPEG", quality=quality)
            data = buf.getvalue()

        img.close()
        return data

    # ------------------------------------------------------------------ #
    #  通用 OCR → 预分类 → 专用 API
    # ------------------------------------------------------------------ #

    def preprocess_and_classify(self, image_path: str) -> tuple[bytes, ImageType]:
        """预处理 + 通用 OCR 预分类（免费额度），供批量优先处理证件图。"""
        image_data = self.preprocess_image(image_path)
        img_type = self._classify_by_general_ocr(image_data)
        return image_data, img_type

    def extract_as(self, image_data: bytes, img_type: ImageType,
                   *, allow_fallback: bool = True) -> tuple:
        """
        按预分类类型调用专用 API；失败时可选兜底尝试全部专用 API。
        返回 (ImageType, result_dict)。
        """
        if img_type == ImageType.IDCARD_FRONT:
            result = self._idcard(image_data, "front")
            if result.get("success"):
                return ImageType.IDCARD_FRONT, result
            logger.debug("预分类为正面但识别失败，退回逐步尝试")

        elif img_type == ImageType.IDCARD_BACK:
            result = self._idcard(image_data, "back")
            if result.get("success"):
                return ImageType.IDCARD_BACK, result
            logger.debug("预分类为背面但识别失败，退回逐步尝试")

        elif img_type == ImageType.BUSINESS_LICENSE:
            result = self._business_license(image_data)
            if result.get("success"):
                return ImageType.BUSINESS_LICENSE, result
            logger.debug("预分类为营业执照但识别失败，退回逐步尝试")

        if allow_fallback:
            return self._fallback_try_all(image_data)

        return ImageType.UNKNOWN, {
            "success": False,
            "error": "专用 API 识别失败且未启用兜底",
        }

    def try_extract(self, image_path: str) -> tuple:
        """
        通用 OCR 预分类 → 只调对应的专用 API。
        预分类失败时依次尝试所有专用 API。
        返回 (ImageType, result_dict)。
        """
        image_data, img_type = self.preprocess_and_classify(image_path)
        return self.extract_as(image_data, img_type, allow_fallback=True)

    def _classify_by_general_ocr(self, image_data: bytes) -> ImageType:
        """通用 OCR 获取文字 → 关键词匹配分类（50000次/天免费）"""
        try:
            result = self._retry(lambda: self.client.basicGeneral(image_data))
        except Exception as e:
            logger.debug("通用 OCR 失败: %s", e)
            return ImageType.UNKNOWN

        if "error_code" in result and result["error_code"] != 0:
            logger.debug("通用 OCR 错误: %s", result.get("error_msg", ""))
            return ImageType.UNKNOWN

        words_list = result.get("words_result", [])
        text = "".join(item.get("words", "") for item in words_list)

        if not text.strip():
            return ImageType.UNKNOWN

        # 关键词评分
        front_score = sum(1 for kw in self.FRONT_KW if kw in text)
        back_score = sum(1 for kw in self.BACK_KW if kw in text)
        biz_score = sum(1 for kw in self.BIZ_KW if kw in text)

        # 优先级：营业执照特征明显 → 身份证背面 → 身份证正面
        if biz_score >= 2 or "统一社会信用代码" in text:
            return ImageType.BUSINESS_LICENSE
        if "营业执照" in text and front_score <= 1:
            return ImageType.BUSINESS_LICENSE

        if back_score >= 2:
            return ImageType.IDCARD_BACK
        if "居民身份证" in text and biz_score == 0:
            return ImageType.IDCARD_BACK

        if front_score >= 2:
            return ImageType.IDCARD_FRONT
        if "姓名" in text or "性别" in text:
            return ImageType.IDCARD_FRONT

        return ImageType.UNKNOWN

    def _fallback_try_all(self, image_data: bytes) -> tuple:
        """兜底：依次尝试所有专用 API"""
        result = self._idcard(image_data, "front")
        if result.get("success"):
            return ImageType.IDCARD_FRONT, result

        result = self._idcard(image_data, "back")
        if result.get("success"):
            return ImageType.IDCARD_BACK, result

        result = self._business_license(image_data)
        if result.get("success"):
            return ImageType.BUSINESS_LICENSE, result

        return ImageType.UNKNOWN, {
            "success": False,
            "error": "所有专用 API 均未识别成功",
        }

    # ------------------------------------------------------------------ #
    #  身份证识别
    # ------------------------------------------------------------------ #

    def _idcard(self, image_data: bytes, side: str) -> dict:
        options = {"detect_direction": "true", "detect_risk": "false"}
        try:
            result = self._retry(lambda: self.client.idcard(
                image_data, side, options
            ))
        except Exception as e:
            return {"success": False, "error": str(e)}
        return self._parse_idcard(result, side)

    def _parse_idcard(self, result: dict, side: str) -> dict:
        parsed = {"success": False, "error": None}

        if "error_code" in result and result["error_code"] != 0:
            code = result["error_code"]
            msg = result.get("error_msg", "unknown")
            if code in (216600, 216100):
                parsed["error"] = f"not_idcard ({code})"
            else:
                parsed["error"] = f"{msg} ({code})"
            return parsed

        words = result.get("words_result", {})
        if not words:
            parsed["error"] = "no result"
            return parsed

        parsed["success"] = True
        if side == "front":
            parsed["name"] = (words.get("姓名") or {}).get("words", "")
            parsed["gender"] = (words.get("性别") or {}).get("words", "")
            parsed["ethnicity"] = (words.get("民族") or {}).get("words", "")
            parsed["birth_date"] = (words.get("出生") or words.get("出生日期") or {}).get("words", "")
            parsed["address"] = (words.get("住址") or {}).get("words", "")
            parsed["id_number"] = (words.get("公民身份号码") or {}).get("words", "")
            if not parsed["name"] and not parsed["gender"] and not parsed["address"]:
                parsed["success"] = False
                parsed["error"] = "not_idcard_front (missing front fields)"
        else:
            parsed["issue_authority"] = (words.get("签发机关") or {}).get("words", "")
            # 百度 API 返回两种格式：
            #   格式1: "有效期限" = "2024.12.12-2044.12.12"
            #   格式2: "签发日期" + "失效日期" 分开返回
            valid_period = (words.get("有效期限") or {}).get("words", "")
            issue_date = (words.get("签发日期") or {}).get("words", "")
            expiry_date = (words.get("失效日期") or {}).get("words", "")
            if valid_period:
                parsed["valid_period"] = valid_period
            elif issue_date or expiry_date:
                parsed["valid_period"] = f"{issue_date}-{expiry_date}"
            else:
                parsed["valid_period"] = ""
            if not parsed["issue_authority"] and not parsed["valid_period"]:
                parsed["success"] = False
                parsed["error"] = "not_idcard_back (missing back fields)"

        return parsed

    # ------------------------------------------------------------------ #
    #  营业执照识别
    # ------------------------------------------------------------------ #

    def _business_license(self, image_data: bytes) -> dict:
        options = {"detect_direction": "true"}
        try:
            result = self._retry(lambda: self.client.businessLicense(
                image_data, options
            ))
        except Exception as e:
            return {"success": False, "error": str(e)}
        return self._parse_biz(result)

    def _parse_biz(self, result: dict) -> dict:
        parsed = {"success": False, "error": None}

        if "error_code" in result and result["error_code"] != 0:
            code = result["error_code"]
            msg = result.get("error_msg", "unknown")
            if code in (216600, 216100):
                parsed["error"] = f"not_biz_license ({code})"
            else:
                parsed["error"] = f"{msg} ({code})"
            return parsed

        words = result.get("words_result", {})
        if not words:
            parsed["error"] = "no result"
            return parsed

        parsed["success"] = True

        cc = words.get("社会信用代码") or words.get("统一社会信用代码") or {}
        parsed["credit_code"] = cc.get("words", "")

        cn = words.get("名称") or words.get("公司名称") or words.get("单位名称") or {}
        parsed["company_name"] = cn.get("words", "")

        ca = words.get("地址") or words.get("住所") or words.get("营业场所") or {}
        parsed["company_address"] = ca.get("words", "")

        lp = words.get("法定代表人") or {}
        parsed["legal_person"] = lp.get("words", "") if lp else ""
        rc = words.get("注册资本") or {}
        parsed["registered_capital"] = rc.get("words", "") if rc else ""

        return parsed

    # ------------------------------------------------------------------ #
    #  重试逻辑
    # ------------------------------------------------------------------ #

    def _retry(self, fn, max_retries: int = 3):
        last_error = None
        for attempt in range(max_retries):
            try:
                result = fn()
                if "error_code" in result and result["error_code"] != 0:
                    em = result.get("error_msg", "")
                    if "image" in em.lower() or "format" in em.lower():
                        return result
                    if "qps" in em.lower() or "limit" in em.lower():
                        wait = (attempt + 1) * 1.5
                        logger.warning("QPS 超限，等待 %.1fs", wait)
                        time.sleep(wait)
                        continue
                    return result
                return result
            except Exception as e:
                last_error = e
                if attempt < max_retries - 1:
                    wait = (attempt + 1) * 1.0
                    logger.warning("API 异常 (尝试 %d/%d): %s，%.1fs 后重试",
                                   attempt + 1, max_retries, e, wait)
                    time.sleep(wait)
        raise last_error or RuntimeError("API 调用失败")
