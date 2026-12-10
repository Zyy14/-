"""
中文地址 → 英文地址 / 城市 / 省份 / 邮政编码
用于对接邓白氏申请表。

策略（优先 DeepSeek，无 Key / 失败则规则兜底）：
1. DeepSeek：结构化输出 street/city/province/postal（推荐）
2. 规则：解析省市区 + 词表/拼音 + 城市邮编表
"""

from __future__ import annotations

import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

try:
    from pypinyin import lazy_pinyin, Style
    HAS_PINYIN = True
except ImportError:
    HAS_PINYIN = False

# 进程内缓存，避免同地址重复打 API
_LLM_CACHE: dict[str, dict] = {}


# 省（含直辖市/自治区/特别行政区）
PROVINCE_EN = {
    "北京": "Beijing", "北京市": "Beijing",
    "天津": "Tianjin", "天津市": "Tianjin",
    "上海": "Shanghai", "上海市": "Shanghai",
    "重庆": "Chongqing", "重庆市": "Chongqing",
    "河北": "Hebei", "河北省": "Hebei",
    "山西": "Shanxi", "山西省": "Shanxi",
    "辽宁": "Liaoning", "辽宁省": "Liaoning",
    "吉林": "Jilin", "吉林省": "Jilin",
    "黑龙江": "Heilongjiang", "黑龙江省": "Heilongjiang",
    "江苏": "Jiangsu", "江苏省": "Jiangsu",
    "浙江": "Zhejiang", "浙江省": "Zhejiang",
    "安徽": "Anhui", "安徽省": "Anhui",
    "福建": "Fujian", "福建省": "Fujian",
    "江西": "Jiangxi", "江西省": "Jiangxi",
    "山东": "Shandong", "Shandong": "Shandong", "山东省": "Shandong",
    "河南": "Henan", "河南省": "Henan",
    "湖北": "Hubei", "湖北省": "Hubei",
    "湖南": "Hunan", "湖南省": "Hunan",
    "广东": "Guangdong", "广东省": "Guangdong",
    "海南": "Hainan", "海南省": "Hainan",
    "四川": "Sichuan", "四川省": "Sichuan",
    "贵州": "Guizhou", "贵州省": "Guizhou",
    "云南": "Yunnan", "云南省": "Yunnan",
    "陕西": "Shaanxi", "陕西省": "Shaanxi",
    "甘肃": "Gansu", "甘肃省": "Gansu",
    "青海": "Qinghai", "青海省": "Qinghai",
    "台湾": "Taiwan", "台湾省": "Taiwan",
    "内蒙古": "Inner Mongolia", "内蒙古自治区": "Inner Mongolia",
    "广西": "Guangxi", "广西壮族自治区": "Guangxi",
    "西藏": "Tibet", "西藏自治区": "Tibet",
    "宁夏": "Ningxia", "宁夏回族自治区": "Ningxia",
    "新疆": "Xinjiang", "新疆维吾尔自治区": "Xinjiang",
    "香港": "Hong Kong", "香港特别行政区": "Hong Kong",
    "澳门": "Macao", "澳门特别行政区": "Macao",
}

# 常见城市英文名（地级市 / 常用名）
CITY_EN = {
    "北京": "Beijing", "天津": "Tianjin", "上海": "Shanghai", "重庆": "Chongqing",
    "广州": "Guangzhou", "深圳": "Shenzhen", "东莞": "Dongguan", "佛山": "Foshan",
    "珠海": "Zhuhai", "中山": "Zhongshan", "惠州": "Huizhou", "汕头": "Shantou",
    "江门": "Jiangmen", "湛江": "Zhanjiang", "茂名": "Maoming", "肇庆": "Zhaoqing",
    "韶关": "Shaoguan", "河源": "Heyuan", "梅州": "Meizhou", "汕尾": "Shanwei",
    "阳江": "Yangjiang", "清远": "Qingyuan", "潮州": "Chaozhou", "揭阳": "Jieyang",
    "云浮": "Yunfu",
    "武汉": "Wuhan", "襄阳": "Xiangyang", "宜昌": "Yichang", "黄石": "Huangshi",
    "十堰": "Shiyan", "荆州": "Jingzhou", "荆门": "Jingmen", "鄂州": "Ezhou",
    "孝感": "Xiaogan", "黄冈": "Huanggang", "咸宁": "Xianning", "随州": "Suizhou",
    "恩施": "Enshi", "仙桃": "Xiantao", "潜江": "Qianjiang", "天门": "Tianmen",
    "成都": "Chengdu", "绵阳": "Mianyang", "德阳": "Deyang", "南充": "Nanchong",
    "宜宾": "Yibin", "自贡": "Zigong", "乐山": "Leshan", "泸州": "Luzhou",
    "达州": "Dazhou", "内江": "Neijiang", "遂宁": "Suining", "攀枝花": "Panzhihua",
    "眉山": "Meishan", "广安": "Guangan", "资阳": "Ziyang", "凉山": "Liangshan",
    "巴中": "Bazhong", "广元": "Guangyuan", "雅安": "Yaan", "阿坝": "Aba", "甘孜": "Garze",
    "西安": "Xian", "咸阳": "Xianyang", "宝鸡": "Baoji", "渭南": "Weinan",
    "延安": "Yanan", "汉中": "Hanzhong", "榆林": "Yulin", "安康": "Ankang", "商洛": "Shangluo",
    "铜川": "Tongchuan",
    "杭州": "Hangzhou", "宁波": "Ningbo", "温州": "Wenzhou", "嘉兴": "Jiaxing",
    "湖州": "Huzhou", "绍兴": "Shaoxing", "金华": "Jinhua", "衢州": "Quzhou",
    "舟山": "Zhoushan", "台州": "Taizhou", "丽水": "Lishui",
    "南京": "Nanjing", "苏州": "Suzhou", "无锡": "Wuxi", "常州": "Changzhou",
    "南通": "Nantong", "扬州": "Yangzhou", "盐城": "Yancheng", "徐州": "Xuzhou",
    "连云港": "Lianyungang", "淮安": "Huaian", "镇江": "Zhenjiang", "泰州": "Taizhou",
    "宿迁": "Suqian",
    "济南": "Jinan", "青岛": "Qingdao", "烟台": "Yantai", "潍坊": "Weifang",
    "临沂": "Linyi", "淄博": "Zibo", "济宁": "Jining", "威海": "Weihai",
    "东营": "Dongying", "泰安": "Taian", "德州": "Dezhou", "聊城": "Liaocheng",
    "滨州": "Binzhou", "菏泽": "Heze", "枣庄": "Zaozhuang", "日照": "Rizhao",
    "福州": "Fuzhou", "厦门": "Xiamen", "泉州": "Quanzhou", "漳州": "Zhangzhou",
    "莆田": "Putian", "三明": "Sanming", "南平": "Nanping", "龙岩": "Longyan", "宁德": "Ningde",
    "长沙": "Changsha", "株洲": "Zhuzhou", "湘潭": "Xiangtan", "衡阳": "Hengyang",
    "岳阳": "Yueyang", "常德": "Changde", "张家界": "Zhangjiajie", "益阳": "Yiyang",
    "郴州": "Chenzhou", "永州": "Yongzhou", "怀化": "Huaihua", "娄底": "Loudi", "湘西": "Xiangxi",
    "郑州": "Zhengzhou", "洛阳": "Luoyang", "开封": "Kaifeng", "南阳": "Nanyang",
    "安阳": "Anyang", "新乡": "Xinxiang", "许昌": "Xuchang", "平顶山": "Pingdingshan",
    "焦作": "Jiaozuo", "商丘": "Shangqiu", "周口": "Zhoukou", "信阳": "Xinyang",
    "驻马店": "Zhumadian", "漯河": "Luohe", "鹤壁": "Hebi", "濮阳": "Puyang", "三门峡": "Sanmenxia",
    "合肥": "Hefei", "芜湖": "Wuhu", "蚌埠": "Bengbu", "淮南": "Huainan",
    "马鞍山": "Maanshan", "淮北": "Huaibei", "铜陵": "Tongling", "安庆": "Anqing",
    "黄山": "Huangshan", "滁州": "Chuzhou", "阜阳": "Fuyang", "宿州": "Suzhou",
    "六安": "Luan", "亳州": "Bozhou", "池州": "Chizhou", "宣城": "Xuancheng",
    "南昌": "Nanchang", "九江": "Jiujiang", "赣州": "Ganzhou", "上饶": "Shangrao",
    "宜春": "Yichun", "吉安": "Jian", "抚州": "Fuzhou", "萍乡": "Pingxiang",
    "新余": "Xinyu", "鹰潭": "Yingtan", "景德镇": "Jingdezhen",
    "石家庄": "Shijiazhuang", "唐山": "Tangshan", "保定": "Baoding", "邯郸": "Handan",
    "廊坊": "Langfang", "沧州": "Cangzhou", "秦皇岛": "Qinhuangdao", "邢台": "Xingtai",
    "张家口": "Zhangjiakou", "承德": "Chengde", "衡水": "Hengshui",
    "太原": "Taiyuan", "大同": "Datong", "运城": "Yuncheng", "临汾": "Linfen",
    "长治": "Changzhi", "晋中": "Jinzhong", "晋城": "Jincheng", "朔州": "Shuozhou",
    "忻州": "Xinzhou", "吕梁": "Lvliang", "阳泉": "Yangquan",
    "沈阳": "Shenyang", "大连": "Dalian", "鞍山": "Anshan", "抚顺": "Fushun",
    "本溪": "Benxi", "丹东": "Dandong", "锦州": "Jinzhou", "营口": "Yingkou",
    "阜新": "Fuxin", "辽阳": "Liaoyang", "盘锦": "Panjin", "铁岭": "Tieling",
    "朝阳": "Chaoyang", "葫芦岛": "Huludao",
    "长春": "Changchun", "吉林": "Jilin", "四平": "Siping", "辽源": "Liaoyuan",
    "通化": "Tonghua", "白山": "Baishan", "松原": "Songyuan", "白城": "Baicheng",
    "延边": "Yanbian",
    "哈尔滨": "Harbin", "齐齐哈尔": "Qiqihar", "牡丹江": "Mudanjiang",
    "佳木斯": "Jiamusi", "大庆": "Daqing", "鸡西": "Jixi", "双鸭山": "Shuangyashan",
    "伊春": "Yichun", "七台河": "Qitaihe", "鹤岗": "Hegang", "绥化": "Suihua",
    "黑河": "Heihe", "大兴安岭": "Daxinganling",
    "昆明": "Kunming", "曲靖": "Qujing", "玉溪": "Yuxi", "保山": "Baoshan",
    "昭通": "Zhaotong", "丽江": "Lijiang", "普洱": "Puer", "临沧": "Lincang",
    "贵阳": "Guiyang", "遵义": "Zunyi", "六盘水": "Liupanshui", "安顺": "Anshun",
    "毕节": "Bijie", "铜仁": "Tongren",
    "南宁": "Nanning", "柳州": "Liuzhou", "桂林": "Guilin", "梧州": "Wuzhou",
    "北海": "Beihai", "防城港": "Fangchenggang", "钦州": "Qinzhou", "贵港": "Guigang",
    "玉林": "Yulin", "百色": "Baise", "贺州": "Hezhou", "河池": "Hechi",
    "来宾": "Laibin", "崇左": "Chongzuo",
    "海口": "Haikou", "三亚": "Sanya", "三沙": "Sansha", "儋州": "Danzhou",
    "兰州": "Lanzhou", "天水": "Tianshui", "白银": "Baiyin", "武威": "Wuwei",
    "张掖": "Zhangye", "平凉": "Pingliang", "酒泉": "Jiuquan", "庆阳": "Qingyang",
    "定西": "Dingxi", "陇南": "Longnan",
    "西宁": "Xining", "海东": "Haidong",
    "银川": "Yinchuan", "石嘴山": "Shizuishan", "吴忠": "Wuzhong", "固原": "Guyuan", "中卫": "Zhongwei",
    "乌鲁木齐": "Urumqi", "克拉玛依": "Karamay", "吐鲁番": "Turpan", "哈密": "Hami",
    "呼和浩特": "Hohhot", "包头": "Baotou", "赤峰": "Chifeng", "通辽": "Tongliao",
    "鄂尔多斯": "Ordos", "呼伦贝尔": "Hulunbuir", "巴彦淖尔": "Bayannur", "乌兰察布": "Ulanqab",
    "拉萨": "Lhasa",
    "西咸新区": "Xixian New Area", "空港新城": "Airport New City",
    "襄阳高新技术开发区": "Xiangyang High-tech Zone",
    "阳春": "Yangchun", "谷城": "Gucheng", "枝江": "Zhijiang", "赤壁": "Chibi",
}

# 常见城市邮编（市级默认，精确到区更佳时另表）
CITY_POSTAL = {
    "北京": "100000", "上海": "200000", "天津": "300000", "重庆": "400000",
    "广州": "510000", "深圳": "518000", "东莞": "523000", "佛山": "528000",
    "珠海": "519000", "中山": "528400", "惠州": "516000", "汕头": "515000",
    "江门": "529000", "湛江": "524000", "茂名": "525000", "肇庆": "526000",
    "韶关": "512000", "河源": "517000", "梅州": "514000", "汕尾": "516600",
    "阳江": "529500", "清远": "511500", "潮州": "521000", "揭阳": "522000",
    "云浮": "527300", "阳春": "529600",
    "武汉": "430000", "襄阳": "441000", "宜昌": "443000", "黄石": "435000",
    "十堰": "442000", "荆州": "434000", "荆门": "448000", "鄂州": "436000",
    "孝感": "432000", "黄冈": "438000", "咸宁": "437000", "随州": "441300",
    "恩施": "445000",     "襄阳": "441000", "谷城": "441700", "枝江": "443200", "宜昌": "443000",
    "赤壁": "437300", "咸宁": "437000", "阳春": "529600", "阳江": "529500",
    "西咸": "710000", "西安": "710000", "咸阳": "712000",
    "成都": "610000", "绵阳": "621000", "德阳": "618000", "南充": "637000",
    "宜宾": "644000", "自贡": "643000", "乐山": "614000", "泸州": "646000",
    "达州": "635000", "巴中": "636000", "广元": "628000",
    "西安": "710000", "咸阳": "712000", "宝鸡": "721000", "渭南": "714000",
    "延安": "716000", "汉中": "723000", "榆林": "719000", "安康": "725000",
    "商洛": "726000", "铜川": "727000",
    "杭州": "310000", "宁波": "315000", "温州": "325000", "嘉兴": "314000",
    "湖州": "313000", "绍兴": "312000", "金华": "321000", "衢州": "324000",
    "舟山": "316000", "台州": "318000", "丽水": "323000",
    "南京": "210000", "苏州": "215000", "无锡": "214000", "常州": "213000",
    "南通": "226000", "扬州": "225000", "盐城": "224000", "徐州": "221000",
    "连云港": "222000", "淮安": "223000", "镇江": "212000", "泰州": "225300",
    "宿迁": "223800",
    "济南": "250000", "青岛": "266000", "烟台": "264000", "潍坊": "261000",
    "临沂": "276000", "淄博": "255000", "济宁": "272000", "威海": "264200",
    "福州": "350000", "厦门": "361000", "泉州": "362000", "漳州": "363000",
    "长沙": "410000", "株洲": "412000", "湘潭": "411100", "衡阳": "421000",
    "郑州": "450000", "洛阳": "471000", "开封": "475000", "南阳": "473000",
    "合肥": "230000", "芜湖": "241000", "蚌埠": "233000",
    "南昌": "330000", "九江": "332000", "赣州": "341000",
    "石家庄": "050000", "唐山": "063000", "保定": "071000",
    "太原": "030000", "大同": "037000",
    "沈阳": "110000", "大连": "116000", "鞍山": "114000",
    "长春": "130000", "吉林": "132000",
    "哈尔滨": "150000", "齐齐哈尔": "161000", "大庆": "163000",
    "昆明": "650000", "贵阳": "550000", "南宁": "530000", "桂林": "541000",
    "海口": "570000", "三亚": "572000",
    "兰州": "730000", "西宁": "810000", "银川": "750000", "乌鲁木齐": "830000",
    "呼和浩特": "010000", "包头": "014000", "拉萨": "850000",
}

# 地址用词（长词优先）
ADDR_WORD_MAP = [
    ("高新技术开发区", "High-tech Development Zone"),
    ("经济技术开发区", "Economic and Technological Development Zone"),
    ("高新技术产业开发区", "High-tech Industrial Development Zone"),
    ("电子商务产业园", "E-commerce Industrial Park"),
    ("住所申报", ""),
    ("交叉口", "Intersection"),
    ("办事处", "Office"),
    ("管理委员会", "Administrative Committee"),
    ("工业园", "Industrial Park"),
    ("产业园", "Industrial Park"),
    ("科技园", "Science Park"),
    ("创业园", "Entrepreneurship Park"),
    ("写字楼", "Office Building"),
    ("商业街", "Commercial Street"),
    ("步行街", "Pedestrian Street"),
    ("居民委员会", "Residents Committee"),
    ("村民委员会", "Villagers Committee"),
    ("街道办", "Sub-district Office"),
    ("街道办事处", "Sub-district Office"),
    ("居委会", "Residents Committee"),
    ("村委会", "Villagers Committee"),
    ("社区", "Community"),
    ("小区", "Community"),
    ("街道", "Sub-district"),
    ("大道", "Avenue"),
    ("大街", "Street"),
    ("中路", "Middle Road"),
    ("东路", "East Road"),
    ("西路", "West Road"),
    ("南路", "South Road"),
    ("北路", "North Road"),
    ("路", "Road"),
    ("街", "Street"),
    ("巷", "Lane"),
    ("弄", "Alley"),
    ("号", "No."),
    ("室", "Room"),
    ("栋", "Building"),
    ("幢", "Building"),
    ("座", "Block"),
    ("单元", "Unit"),
    ("层", "Floor"),
    ("楼", "Building"),
    ("房", "Room"),
    ("开发区", "Development Zone"),
    ("高新区", "High-tech Zone"),
    ("区", "District"),
    ("县", "County"),
    ("市", "City"),
    ("镇", "Town"),
    ("乡", "Township"),
    ("村", "Village"),
    ("组", "Group"),
    ("东", "East"),
    ("西", "West"),
    ("南", "South"),
    ("北", "North"),
    ("中", "Middle"),
]


def _to_pinyin_title(text: str) -> str:
    if not text:
        return ""
    if not HAS_PINYIN:
        return text
    parts = lazy_pinyin(text, style=Style.NORMAL)
    return "".join(p.capitalize() for p in parts if p)


def parse_cn_address(address: str) -> dict:
    """
    解析中文地址。
    返回 province_cn, city_cn, district_cn, street_cn
    """
    addr = (address or "").strip()
    addr = re.sub(r"\s+", "", addr)
    result = {"province_cn": "", "city_cn": "", "district_cn": "", "street_cn": addr}

    if not addr:
        return result

    rest = addr

    # 1) 省 / 直辖市 / 自治区（地级「XX市」不当省）
    m = re.match(
        r"^(北京市|天津市|上海市|重庆市|"
        r"内蒙古自治区|广西壮族自治区|西藏自治区|宁夏回族自治区|新疆维吾尔自治区|"
        r"[^市县区]{2,3}省)",
        rest,
    )
    if m:
        result["province_cn"] = m.group(1)
        rest = rest[m.end():]

    # 2) 市 / 自治州 / 地区 / 盟 / 新区
    m = re.match(r"^([^省]{1,8}?(?:自治州|地区|盟|新区))", rest)
    if not m:
        m = re.match(r"^([^省区县]{2,6}市)", rest)
    if m:
        result["city_cn"] = m.group(1)
        rest = rest[m.end():]
    elif result["province_cn"] in ("北京市", "天津市", "上海市", "重庆市"):
        result["city_cn"] = result["province_cn"].replace("市", "")
    else:
        # 「襄阳高新技术开发区」→ 市=襄阳，区=高新技术开发区
        m2 = re.match(
            r"^(.{2,4}?)(高新技术产业开发区|高新技术开发区|经济技术开发区|高新区|开发区)",
            rest,
        )
        if m2:
            city = m2.group(1)
            if not city.endswith("市"):
                city = city + "市"
            result["city_cn"] = city
            result["district_cn"] = m2.group(2)
            rest = rest[m2.end():]

    # 3) 区县（若上一步未吃掉）
    if not result["district_cn"]:
        m = re.match(r"^(.{1,12}?(?:自治区|地区|新区|开发区|区|县|市|旗))", rest)
        if m:
            # 避免把整段街道误吃：区县名通常较短
            cand = m.group(1)
            if len(cand) <= 12:
                result["district_cn"] = cand
                rest = rest[m.end():]

    result["street_cn"] = rest
    return result


def _city_key(city_cn: str) -> str:
    s = city_cn or ""
    for suf in ("自治州", "地区", "新区", "盟", "市"):
        if s.endswith(suf) and s != suf:
            s = s[: -len(suf)]
            break
    return s


def _translate_street(street: str) -> str:
    """把剩余街道中文翻成英文：门牌规则 → 用词替换 → 拼音。"""
    s = street.strip()
    s = re.sub(r"[（(]\s*住所申报\s*[)）]", "", s)
    s = s.replace("（", "(").replace("）", ")")

    # 门牌/房号优先（避免「7 No.809 Room」）
    s = re.sub(r"(\d+)号之[一一]*(\d+)", r"No.\1-\2", s)
    s = re.sub(r"(\d+)号之(\d+)", r"No.\1-\2", s)
    s = re.sub(r"(\d+)号", r"No.\1 ", s)
    s = re.sub(r"(\d+)室", r"Room \1 ", s)
    s = re.sub(r"([A-Za-z])栋(\d+)", r"Building \1, \2 ", s)
    s = re.sub(r"([A-Za-z])栋", r"Building \1 ", s)
    s = re.sub(r"(\d+)栋", r"Building \1 ", s)
    s = re.sub(r"(\d+)幢", r"Building \1 ", s)
    s = re.sub(r"(\d+)单元", r"Unit \1 ", s)
    s = re.sub(r"(\d+)层", r"Floor \1 ", s)
    s = re.sub(r"与", " and ", s)

    for cn, en in sorted(ADDR_WORD_MAP, key=lambda x: -len(x[0])):
        if cn in s:
            s = s.replace(cn, f" {en} " if en else " ")

    out = []
    buf = []

    def flush():
        nonlocal buf
        if buf:
            chunk = "".join(buf)
            out.append(_to_pinyin_title(chunk) if HAS_PINYIN else chunk)
            buf = []

    for ch in s:
        if "\u4e00" <= ch <= "\u9fff":
            buf.append(ch)
        else:
            flush()
            out.append(ch)
    flush()

    text = "".join(out)
    text = re.sub(r"\s+", " ", text).strip(" ,;")
    text = re.sub(r"No\.\s*", "No.", text)
    return text


def translate_address_rules(
    cn_address: str,
    province_hint: str = "",
    city_hint: str = "",
    postal_hint: str = "",
) -> dict:
    """
    规则/拼音兜底。
    返回:
      street_en, city_en, province_en, postal_code, province_cn, city_cn,
      warnings (list)
    """
    warnings = []
    parsed = parse_cn_address(cn_address)

    province_cn = parsed["province_cn"] or province_hint
    city_cn = parsed["city_cn"] or city_hint
    district_cn = parsed["district_cn"]
    street_cn = parsed["street_cn"]

    # 若 hint 是「广东省」这类
    if province_hint and not parsed["province_cn"]:
        province_cn = province_hint
    if city_hint and not parsed["city_cn"]:
        city_cn = city_hint if city_hint.endswith(("市", "州", "盟")) else city_hint

    province_en = ""
    for k, v in PROVINCE_EN.items():
        if province_cn == k or province_cn.startswith(k):
            province_en = v
            break
    if not province_en and province_cn:
        province_en = _to_pinyin_title(province_cn.replace("省", "").replace("市", ""))
        warnings.append(f"省份英文用拼音兜底: {province_cn}")

    city_key = _city_key(city_cn)
    city_en = CITY_EN.get(city_key) or CITY_EN.get(city_cn)
    if not city_en and city_cn:
        city_en = _to_pinyin_title(city_key)
        warnings.append(f"城市英文用拼音兜底: {city_cn}")

    # 无省份时，常见地级市反推（如 阳春市 → 广东）
    if not province_en and city_key:
        CITY_TO_PROV = {
            "阳春": "Guangdong", "阳江": "Guangdong",
            "广州": "Guangdong", "佛山": "Guangdong",
            "东莞": "Guangdong", "深圳": "Guangdong",
            "谷城": "Hubei", "襄阳": "Hubei",
            "枝江": "Hubei", "宜昌": "Hubei",
            "赤壁": "Hubei", "咸宁": "Hubei",
            "武汉": "Hubei", "荆门": "Hubei", "鄂州": "Hubei",
            "西咸": "Shaanxi", "西安": "Shaanxi", "咸阳": "Shaanxi",
            "南京": "Jiangsu", "无锡": "Jiangsu", "苏州": "Jiangsu",
            "杭州": "Zhejiang", "合肥": "Anhui", "亳州": "Anhui",
            "济南": "Shandong", "保定": "Hebei",
            "太原": "Shanxi", "临汾": "Shanxi", "运城": "Shanxi", "永济": "Shanxi",
            "昆明": "Yunnan", "贵阳": "Guizhou", "遵义": "Guizhou",
            "毕节": "Guizhou", "都匀": "Guizhou",
            "海口": "Hainan", "哈尔滨": "Heilongjiang",
            "天津": "Tianjin", "北京": "Beijing", "上海": "Shanghai", "重庆": "Chongqing",
        }
        if city_key in CITY_TO_PROV:
            province_en = CITY_TO_PROV[city_key]

    # 街道：区县名也拼进地址前部（英文）
    street_parts = []
    if district_cn:
        if "高新" in district_cn and "开发" in district_cn:
            street_parts.append("High-tech Development Zone")
        elif district_cn.endswith("开发区"):
            street_parts.append("Development Zone")
        elif district_cn.endswith("县"):
            d = district_cn[:-1]
            d_en = CITY_EN.get(d) or _to_pinyin_title(d)
            street_parts.append(f"{d_en} County")
        elif district_cn.endswith("区"):
            d = district_cn[:-1]
            d_en = CITY_EN.get(d) or _to_pinyin_title(d)
            street_parts.append(f"{d_en} District")
        else:
            street_parts.append(_translate_street(district_cn))
    if street_cn:
        street_parts.append(_translate_street(street_cn))
    street_en = ", ".join(p for p in street_parts if p)

    postal = str(postal_hint or "").strip()
    if not postal or not postal.isdigit():
        postal = CITY_POSTAL.get(city_key) or CITY_POSTAL.get(city_cn) or ""
        if not postal:
            warnings.append("未找到邮政编码，需人工补全")

    if not HAS_PINYIN:
        warnings.append("未安装 pypinyin，街道中残留汉字可能需人工检查")

    return {
        "street_en": street_en,
        "city_en": city_en or "",
        "province_en": province_en or "",
        "postal_code": postal,
        "province_cn": province_cn,
        "city_cn": city_cn,
        "district_cn": district_cn,
        "warnings": warnings,
        "source": "rules",
    }


def deepseek_configured() -> bool:
    return bool(os.getenv("DEEPSEEK_API_KEY", "").strip())


def _normalize_llm_result(data: dict, cn_address: str) -> dict:
    street = str(data.get("street_en") or data.get("address_en") or "").strip()
    city = str(data.get("city_en") or data.get("city") or "").strip()
    province = str(data.get("province_en") or data.get("province") or "").strip()
    postal = str(data.get("postal_code") or data.get("zip") or data.get("postal") or "").strip()
    postal = re.sub(r"\D", "", postal)
    if len(postal) != 6:
        postal = ""

    # 不要带 Province 后缀（邓白氏下拉用 Hubei / Guangdong）
    if province:
        province = re.sub(r"\s+Province$", "", province, flags=re.I).strip()
        # 自治区也可写成短名，与 Apple 下拉一致
        region_short = {
            "Inner Mongolia Autonomous Region": "Inner Mongolia",
            "Guangxi Zhuang Autonomous Region": "Guangxi",
            "Tibet Autonomous Region": "Tibet",
            "Ningxia Hui Autonomous Region": "Ningxia",
            "Xinjiang Uygur Autonomous Region": "Xinjiang",
        }
        province = region_short.get(province, province)

    warnings = []
    if not street:
        warnings.append("DeepSeek 未返回街道英文")
    if not city:
        warnings.append("DeepSeek 未返回城市英文")
    if not province:
        warnings.append("DeepSeek 未返回省份英文")
    if not postal:
        warnings.append("DeepSeek 未给出可靠邮编，需人工确认")

    parsed = parse_cn_address(cn_address)
    return {
        "street_en": street,
        "city_en": city,
        "province_en": province,
        "postal_code": postal,
        "province_cn": parsed.get("province_cn") or "",
        "city_cn": parsed.get("city_cn") or "",
        "district_cn": parsed.get("district_cn") or "",
        "warnings": warnings,
        "source": "deepseek",
    }


def _deepseek_chat(messages: list[dict], temperature: float = 0.1) -> str:
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("未配置 DEEPSEEK_API_KEY")
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip() or "deepseek-chat"
    base = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    url = f"{base}/chat/completions"
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    last_err: Exception | None = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            return body["choices"][0]["message"]["content"]
        except (urllib.error.URLError, TimeoutError, ssl.SSLError, json.JSONDecodeError) as e:
            last_err = e
            time.sleep(1.5 * (attempt + 1))
    assert last_err is not None
    raise last_err


_SYSTEM_PROMPT = """你是中国地址标准化助手。英文必须按 Google Maps（谷歌地图英文界面）能搜到的写法，供邓白氏(D-U-N-S)申请表填写。

把 street_en + city_en + province_en 拼成一行，应接近谷歌地图英文检索式，例如：
中文：湖北省武汉市江岸区劳动街道解放大道1707号
英文：No. 1707 Jiefang Avenue, Laodong Subdistrict, Jiang'an District, Wuhan, Hubei

规则：
- 汉语拼音按词分写，首字母大写：Jiefang、Laodong、Huarong。禁止 MeiTianHu / ShiFeng 这种每个汉字都大写的拼接。
- 保留行政区划英文：District / County / Town / Township / Subdistrict / Road / Street / Avenue / Lane / Alley / No. / Building / Room / Group
- street_en：不要城市名和省名。从细到粗：门牌号 → 路/村组 → 街道/镇/乡 → 区/县
- city_en：地级市英文（Wuhan, Yueyang, Weifang）。县级市写所属地级市；写不出地级市时再用县级市拼音。不要带 City 后缀。
- province_en：Hubei、Guangdong 等，不要加 Province；直辖市 Beijing/Tianjin/Shanghai/Chongqing；自治区短名 Inner Mongolia/Guangxi/Tibet/Ningxia/Xinjiang
- postal_code：中国6位邮编，按区县尽量精确；不确定则 ""，禁止编造

只输出 JSON，字段：street_en, city_en, province_en, postal_code。不要 markdown。"""


def translate_address_deepseek(
    cn_address: str,
    province_hint: str = "",
    city_hint: str = "",
    postal_hint: str = "",
) -> dict:
    key = f"{cn_address}|{province_hint}|{city_hint}|{postal_hint}"
    if key in _LLM_CACHE:
        return dict(_LLM_CACHE[key])

    user = {
        "address_cn": cn_address,
        "province_hint": province_hint or None,
        "city_hint": city_hint or None,
        "postal_hint": postal_hint or None,
    }
    content = _deepseek_chat([
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ])
    # 容忍偶发围栏
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    data = json.loads(text)
    result = _normalize_llm_result(data, cn_address)
    _LLM_CACHE[key] = result
    return dict(result)


def translate_addresses_deepseek_batch(
    items: list[dict],
) -> list[dict]:
    """
    items: [{address_cn, province_hint?, city_hint?, postal_hint?}, ...]
    返回与 items 等长的翻译结果列表。
    """
    if not items:
        return []

    # 先用缓存命中的
    results: list[Optional[dict]] = [None] * len(items)
    pending_idx: list[int] = []
    pending_payload: list[dict] = []
    for i, it in enumerate(items):
        addr = (it.get("address_cn") or "").strip()
        ph = it.get("province_hint") or ""
        ch = it.get("city_hint") or ""
        zh = it.get("postal_hint") or ""
        key = f"{addr}|{ph}|{ch}|{zh}"
        if key in _LLM_CACHE:
            results[i] = dict(_LLM_CACHE[key])
        else:
            pending_idx.append(i)
            pending_payload.append({
                "id": i,
                "address_cn": addr,
                "province_hint": ph or None,
                "city_hint": ch or None,
                "postal_hint": zh or None,
            })

    # 分批，避免单次过大
    batch_size = int(os.getenv("DEEPSEEK_BATCH_SIZE", "15") or "15")
    for start in range(0, len(pending_payload), batch_size):
        chunk = pending_payload[start:start + batch_size]
        user_msg = (
            "请将下列地址列表逐条翻译为英文，返回 JSON："
            '{"items":[{"id":0,"street_en":"...","city_en":"...","province_en":"...","postal_code":"..."}, ...]}'
            "。id 必须与输入一致。\n"
            + json.dumps(chunk, ensure_ascii=False)
        )
        content = _deepseek_chat([
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ])
        text = content.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        data = json.loads(text)
        rows = data.get("items") if isinstance(data, dict) else data
        if not isinstance(rows, list):
            raise ValueError("DeepSeek 批量返回格式异常")
        by_id = {}
        for row in rows:
            if isinstance(row, dict) and "id" in row:
                by_id[int(row["id"])] = row
        for item in chunk:
            idx = int(item["id"])
            row = by_id.get(idx)
            if not row:
                raise ValueError(f"DeepSeek 批量结果缺少 id={idx}")
            result = _normalize_llm_result(row, item["address_cn"])
            key = f"{item['address_cn']}|{item.get('province_hint') or ''}|{item.get('city_hint') or ''}|{item.get('postal_hint') or ''}"
            _LLM_CACHE[key] = result
            results[idx] = result

    return [r if r is not None else {"street_en": "", "city_en": "", "province_en": "", "postal_code": "", "warnings": ["空结果"], "source": "deepseek"} for r in results]


def translate_address(
    cn_address: str,
    province_hint: str = "",
    city_hint: str = "",
    postal_hint: str = "",
    *,
    use_llm: Optional[bool] = None,
) -> dict:
    """
    主入口：默认有 DEEPSEEK_API_KEY 则走 DeepSeek，失败回退规则翻译。
    use_llm=False 强制规则；True 强制 DeepSeek。
    """
    if use_llm is None:
        use_llm = deepseek_configured()

    if use_llm:
        try:
            result = translate_address_deepseek(
                cn_address, province_hint, city_hint, postal_hint,
            )
            # 关键字段缺失时用规则补齐（尤其邮编）
            if not result.get("postal_code") or not result.get("street_en"):
                rules = translate_address_rules(
                    cn_address, province_hint, city_hint, postal_hint,
                )
                if not result.get("street_en"):
                    result["street_en"] = rules["street_en"]
                if not result.get("city_en"):
                    result["city_en"] = rules["city_en"]
                if not result.get("province_en"):
                    result["province_en"] = rules["province_en"]
                if not result.get("postal_code") and rules.get("postal_code"):
                    result["postal_code"] = rules["postal_code"]
                    result["warnings"] = [
                        w for w in result.get("warnings", [])
                        if "邮编" not in w
                    ] + ["邮编由规则表补齐，请核对"]
                    result["source"] = "deepseek+rules"
            return result
        except Exception as e:
            fallback = translate_address_rules(
                cn_address, province_hint, city_hint, postal_hint,
            )
            fallback["warnings"] = [
                f"DeepSeek 失败已回退规则: {e}"
            ] + list(fallback.get("warnings") or [])
            fallback["source"] = "rules_fallback"
            return fallback

    return translate_address_rules(
        cn_address, province_hint, city_hint, postal_hint,
    )
