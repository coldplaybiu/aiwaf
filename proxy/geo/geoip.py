import logging
import re
from dataclasses import dataclass
from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path

import geoip2.database

logger = logging.getLogger(__name__)

# 省份名称标准化: 去除行政区划后缀以匹配 ECharts 地图名称
_PROVINCE_SUFFIX_RE = re.compile(
    r"(壮族自治区|回族自治区|维吾尔自治区|自治区|特别行政区|省|市)$"
)


def normalize_province(raw: str | None) -> str | None:
    if not raw or raw == "0":
        return None
    return _PROVINCE_SUFFIX_RE.sub("", raw)


@dataclass(frozen=True)
class GeoInfo:
    country_code: str
    country_name: str
    province: str | None = None
    city: str | None = None


class GeoIPLookup:
    def __init__(self, db_path: str, ip2region_path: str | None = None) -> None:
        self.db_path = Path(db_path)
        self.ip2region_path = ip2region_path
        self._ip2region_searcher = None
        if ip2region_path and Path(ip2region_path).exists():
            try:
                from geo import xdb_util, xdb_searcher
                c_buffer = xdb_util.load_content_from_file(ip2region_path)
                self._ip2region_searcher = xdb_searcher.new_with_buffer(xdb_util.IPv4, c_buffer)
                logger.info("ip2region xdb loaded: %s", ip2region_path)
            except Exception as e:
                logger.warning("ip2region xdb load failed: %s", e)

    def lookup(self, ip: str) -> GeoInfo | None:
        base = _cached_country_lookup(str(self.db_path), ip)
        if base is None:
            return None

        # 如果是中国IP, 尝试使用ip2region查询省份
        if base.country_code == "CN" and self._ip2region_searcher is not None:
            try:
                result = self._ip2region_searcher.search(ip)
                if result:
                    # ip2region返回格式: "国家|省份|城市|ISP|国家码"
                    parts = result.split("|")
                    if len(parts) >= 3:
                        province = normalize_province(parts[1])
                        city_raw = parts[2]
                        city = normalize_province(city_raw) if city_raw and city_raw != "0" else None
                        return GeoInfo(
                            country_code=base.country_code,
                            country_name=base.country_name,
                            province=province,
                            city=city,
                        )
            except Exception:
                pass

        return base


@lru_cache(maxsize=10000)
def _cached_country_lookup(db_path: str, ip: str) -> GeoInfo | None:
    try:
        ip_obj = ip_address(ip)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_multicast or ip_obj.is_reserved:
            return None
    except ValueError:
        return None

    path = Path(db_path)
    if not path.exists():
        return None

    try:
        reader = _get_reader(str(path))
        record = reader.country(ip)
        country = record.country
        code = (country.iso_code or "").upper()
        if not code:
            return None
        name = country.names.get("zh-CN") or country.name or code
        return GeoInfo(country_code=code, country_name=name)
    except Exception:
        return None


@lru_cache(maxsize=4)
def _get_reader(path: str) -> geoip2.database.Reader:
    return geoip2.database.Reader(path, mode=geoip2.database.MODE_MMAP)
