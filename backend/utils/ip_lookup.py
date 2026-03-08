# 文件路径: backend/utils/ip_lookup.py
import logging
import os
import re
from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path

logger = logging.getLogger(__name__)

_PROVINCE_SUFFIX_RE = re.compile(
    r"(壮族自治区|回族自治区|维吾尔自治区|自治区|特别行政区|省|市)$"
)

# 省份中心坐标 (经度, 纬度)
PROVINCE_COORDS = {
    "北京": [116.41, 39.90],
    "天津": [117.19, 39.13],
    "河北": [114.48, 38.03],
    "山西": [112.55, 37.87],
    "内蒙古": [111.75, 40.84],
    "辽宁": [123.43, 41.80],
    "吉林": [125.33, 43.90],
    "黑龙江": [126.64, 45.75],
    "上海": [121.47, 31.23],
    "江苏": [118.76, 32.06],
    "浙江": [120.15, 30.29],
    "安徽": [117.28, 31.86],
    "福建": [119.30, 26.08],
    "江西": [115.89, 28.68],
    "山东": [117.00, 36.67],
    "河南": [113.65, 34.76],
    "湖北": [114.34, 30.55],
    "湖南": [112.98, 28.19],
    "广东": [113.26, 23.13],
    "广西": [108.33, 22.84],
    "海南": [110.35, 20.02],
    "重庆": [106.50, 29.53],
    "四川": [104.07, 30.67],
    "贵州": [106.71, 26.57],
    "云南": [102.71, 25.05],
    "西藏": [91.13, 29.65],
    "陕西": [108.95, 34.27],
    "甘肃": [103.83, 36.06],
    "青海": [101.78, 36.62],
    "宁夏": [106.23, 38.49],
    "新疆": [87.62, 43.79],
    "台湾": [121.51, 25.05],
    "香港": [114.17, 22.32],
    "澳门": [113.55, 22.20],
}


def normalize_province(raw: str | None) -> str | None:
    if not raw or raw == "0":
        return None
    return _PROVINCE_SUFFIX_RE.sub("", raw)


class IP2RegionLookup:
    def __init__(self) -> None:
        self._searcher = None
        db_path = os.getenv("IP2REGION_DB_PATH", "")
        if not db_path:
            # 尝试常见路径
            candidates = [
                Path(__file__).resolve().parents[2] / "proxy" / "geo" / "ip2region.xdb",
                Path(__file__).resolve().parents[1] / "geo" / "ip2region.xdb",
                Path("/app/geo/ip2region.xdb"),
            ]
            for p in candidates:
                if p.exists():
                    db_path = str(p)
                    break

        if db_path and Path(db_path).exists():
            try:
                import sys
                # 添加 proxy 目录到 path 以找到 geo 模块, 但后端只需要 xdb_util
                proxy_dir = str(Path(__file__).resolve().parents[2] / "proxy")
                if proxy_dir not in sys.path:
                    sys.path.insert(0, proxy_dir)
                from geo import xdb_util, xdb_searcher
                c_buffer = xdb_util.load_content_from_file(db_path)
                self._searcher = xdb_searcher.new_with_buffer(xdb_util.IPv4, c_buffer)
                logger.info("Backend ip2region loaded: %s", db_path)
            except Exception as e:
                logger.warning("Backend ip2region load failed: %s", e)

    def lookup(self, ip: str) -> dict | None:
        if self._searcher is None:
            return None
        try:
            ip_obj = ip_address(ip)
            if ip_obj.is_private or ip_obj.is_loopback:
                return None
            # ip2region 仅支持 IPv4
            if ip_obj.version != 4:
                return None
        except ValueError:
            return None

        try:
            result = self._searcher.search(ip)
            if not result:
                return None
            # 格式: "国家|区域|省份|城市|ISP"
            parts = result.split("|")
            if len(parts) < 4:
                return None
            province = normalize_province(parts[2])
            city_raw = parts[3]
            city = city_raw if city_raw and city_raw != "0" else None
            return {
                "province": province,
                "city": city,
                "isp": parts[4] if len(parts) > 4 and parts[4] != "0" else None,
            }
        except Exception:
            return None


_instance: IP2RegionLookup | None = None


def get_ip2region() -> IP2RegionLookup:
    global _instance
    if _instance is None:
        _instance = IP2RegionLookup()
    return _instance
