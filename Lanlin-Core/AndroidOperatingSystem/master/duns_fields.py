"""邓白氏读写总表时的列名映射。不依赖 Playwright。"""

FIELD_ALIASES = {
    "公司中文名": ("公司中文名", "公司名称", "公司中文名称"),
    "公司英文名": ("公司英文名", "英文名称", "公司英文名称"),
    "公司地址": ("公司住址街道", "公司地址", "公司英文地址"),
    "城市": ("公司住址城市", "城市"),
    "省份": ("公司住址省份", "省份"),
    "邮政编码": ("公司住址邮编", "邮政编码"),
}

# 新规范：列名「是否有效」，取值「是/否」（另保留「待人工排查」）
USABLE_HEADER_NEW = "是否有效"
USABLE_HEADER_OLD = "是否可用"
USABLE_HEADERS = (USABLE_HEADER_NEW, USABLE_HEADER_OLD)
YES_VALUES = frozenset({"是", "可用"})
NO_VALUES = frozenset({"否", "不可用"})


def is_master_table(headers) -> bool:
    names = {str(h).strip() for h in headers if h}
    return (
        USABLE_HEADER_OLD in names
        or USABLE_HEADER_NEW in names
        or ("公司名称" in names and "异常备注" in names)
    )


def find_usable_header(headers) -> str | None:
    """返回表头里实际存在的有效标记列名（优先是否有效）。"""
    names = [str(h).strip() if h is not None else "" for h in headers]
    for want in USABLE_HEADERS:
        if want in names:
            return want
    return None


def find_usable_col_1based(headers) -> int | None:
    """1-based 列号；找不到返回 None。"""
    name = find_usable_header(headers)
    if not name:
        return None
    for i, h in enumerate(headers):
        if h is not None and str(h).strip() == name:
            return i + 1
    return None


def find_usable_col_0based(headers) -> int | None:
    c = find_usable_col_1based(headers)
    return None if c is None else c - 1


def flag_text(value) -> str:
    return str(value or "").strip()


def flag_is_yes(value) -> bool:
    return flag_text(value) in YES_VALUES


def flag_is_no(value) -> bool:
    return flag_text(value) in NO_VALUES


def normalize_flag(value) -> str:
    """写成新规范：可用→是，不可用→否；其它原样（如待人工排查）。"""
    s = flag_text(value)
    if s in YES_VALUES:
        return "是"
    if s in NO_VALUES:
        return "否"
    return s


def _pick_field(company: dict, *names):
    for n in names:
        v = company.get(n)
        if v is None:
            continue
        s = str(v).strip()
        if s and s not in ("-", "—", "None"):
            return v
    return ""


def canonicalize_company(company: dict) -> dict:
    """把总表列名归一成申请表字段，后续填表逻辑不用改。"""
    out = dict(company)
    for canon, aliases in FIELD_ALIASES.items():
        out[canon] = _pick_field(company, *aliases)
    return out


def usable_ok(company: dict) -> bool:
    """总表有效标记：兼容旧「可用/不可用」与新「是/否」。"""
    usable = flag_text(
        company.get("是否有效")
        or company.get("是否可用")
        or ""
    )
    if not usable:
        return True
    return flag_is_yes(usable)
