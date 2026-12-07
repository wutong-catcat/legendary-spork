import os
import time
from typing import Literal
import httpx
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("ChinaCityGuideMCP")

AMAP_KEY = os.getenv("AMAP_API_KEY", "")
ROBOT_FIXED_CITY = os.getenv("ROBOT_FIXED_CITY", "").strip()

CHAIN_BLACKLIST = {
    "肯德基", "麦当劳", "汉堡王", "必胜客", "星巴克", "瑞幸咖啡",
    "蜜雪冰城", "喜茶", "奈雪的茶", "霸王茶姬", "华莱士", "德克士",
    "赛百味", "达美乐", "萨莉亚", "吉野家", "真功夫", "永和大王",
    "乡村基", "老乡鸡", "杨国福", "张亮麻辣烫", "绝味鸭脖", "周黑鸭"
}

_CACHE: dict[str, tuple[float, str]] = {}
CACHE_TTL = 86400


def _get_cache(key: str) -> str | None:
    if key in _CACHE:
        expire_at, val = _CACHE[key]
        if time.time() < expire_at:
            return val
        del _CACHE[key]
    return None


def _set_cache(key: str, val: str) -> None:
    _CACHE[key] = (time.time() + CACHE_TTL, val)


async def _resolve_city(client: httpx.AsyncClient, city: str) -> str:
    if city and city.strip() not in ("", "当前位置", "本地", "附近"):
        return city.strip()
    if ROBOT_FIXED_CITY:
        return ROBOT_FIXED_CITY

    resp = await client.get("https://restapi.amap.com/v3/ip", params={"key": AMAP_KEY})
    data = resp.json()
    if data.get("status") == "1" and isinstance(data.get("city"), str) and data["city"]:
        return data["city"]
    raise ValueError("自动定位当前城市失败，请明确传入目标中国城市名称。")


def _extract_rating(poi: dict) -> float:
    biz_ext = poi.get("biz_ext", {})
    raw = biz_ext.get("rating") if isinstance(biz_ext, dict) else None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return 0.0


def _extract_cost(poi: dict) -> str:
    biz_ext = poi.get("biz_ext", {})
    raw = biz_ext.get("cost") if isinstance(biz_ext, dict) else None
    if isinstance(raw, (str, int, float)) and str(raw).strip() not in ("", "[]"):
        return f"¥{raw}"
    return "暂无均价"


@mcp.tool()
async def search_scenic_spots(
    city: str = "当前位置",
    level: Literal["5A", "4A", "4A_5A"] = "4A_5A",
    limit: int = 5
) -> str:
    """
    一键筛选指定中国城市（或机器人当前所在城市）的 4A / 5A 级优质景区。
    
    Args:
        city: 目标中国城市名（如"成都"、"杭州"）。默认"当前位置"会自动通过 IP 或固定点位识别。
        level: 景区等级筛选，可选 "5A"、"4A"、"4A_5A"（优先5A，不足时自动用4A补齐）。
        limit: 返回的最大景区数量，默认 5 个。
    """
    if not AMAP_KEY:
        return "服务配置异常：缺少 AMAP_API_KEY。"

    async with httpx.AsyncClient(timeout=8.0) as client:
        try:
            target_city = await _resolve_city(client, city)
        except ValueError as e:
            return str(e)

        cache_key = f"scenic:{target_city}:{level}:{limit}"
        if cached := _get_cache(cache_key):
            return cached

        async def _query(lv: str) -> list[dict]:
            resp = await client.get(
                "https://restapi.amap.com/v3/place/text",
                params={
                    "key": AMAP_KEY,
                    "keywords": f"{lv}景区",
                    "types": "110000",
                    "city": target_city,
                    "citylimit": "true",
                    "extensions": "all",
                    "offset": 15,
                    "page": 1
                }
            )
            data = resp.json()
            if data.get("status") != "1":
                return []
            pois = data.get("pois", [])
            for p in pois:
                p["_tag_level"] = lv
            return pois

        candidates, seen_ids = [], set()
        levels = ["5A", "4A"] if level == "4A_5A" else [level]
        for lv in levels:
            if len(candidates) >= limit and level == "4A_5A":
                break
            pois = await _query(lv)
            pois.sort(key=_extract_rating, reverse=True)
            for p in pois:
                pid = p.get("id", "")
                rating = _extract_rating(p)
                if pid not in seen_ids and (rating == 0.0 or rating >= 4.0):
                    seen_ids.add(pid)
                    candidates.append(p)

        if not candidates:
            return f"未在【{target_city}】检索到符合条件的 {level} 级景区。"

        lines = [f"【{target_city}】精选优质景区（{level}）："]
        for idx, p in enumerate(candidates[:limit], 1):
            rating = _extract_rating(p)
            r_str = f"{rating}分" if rating > 0 else "暂无评分"
            biz_ext = p.get("biz_ext", {})
            open_time = biz_ext.get("open_time", "") if isinstance(biz_ext, dict) else ""
            t_str = f" | 营业时间：{open_time}" if open_time else ""
            lines.append(
                f"{idx}. {p.get('name')} [{p.get('_tag_level')}景区 | 评分：{r_str}]\n"
                f"   地址：{target_city}{p.get('adname', '')}{p.get('address') or '详见地图'}{t_str}"
            )

        output = "\n".join(lines)
        _set_cache(cache_key, output)
        return output


@mcp.tool()
async def search_local_food(
    city: str = "当前位置",
    specialty_keyword: str = "地方特色菜 老字号",
    max_price: int = 0,
    limit: int = 5
) -> str:
    """
    一键检索指定中国城市（或机器人当前所在城市）的高分地方特色美食（自动过滤连锁快餐）。
    
    Args:
        city: 目标中国城市名（如"长沙"、"顺德"）。默认"当前位置"会自动定位。
        specialty_keyword: 地方特色菜系或非遗小吃关键词（如"湘菜"、"牛肉火锅"、"老字号"）。
        max_price: 人均消费上限（元），默认 0 表示不限制价格。
        limit: 返回的最大餐厅数量，默认 5 家。
    """
    if not AMAP_KEY:
        return "服务配置异常：缺少 AMAP_API_KEY。"

    async with httpx.AsyncClient(timeout=8.0) as client:
        try:
            target_city = await _resolve_city(client, city)
        except ValueError as e:
            return str(e)

        cache_key = f"food:{target_city}:{specialty_keyword}:{max_price}:{limit}"
        if cached := _get_cache(cache_key):
            return cached

        resp = await client.get(
            "https://restapi.amap.com/v3/place/text",
            params={
                "key": AMAP_KEY,
                "keywords": specialty_keyword,
                "types": "050000",
                "city": target_city,
                "citylimit": "true",
                "extensions": "all",
                "offset": 25,
                "page": 1
            }
        )
        data = resp.json()
        if data.get("status") != "1":
            return f"检索【{target_city}】美食异常：{data.get('info', '接口繁忙')}"

        filtered = []
        for p in data.get("pois", []):
            name = p.get("name", "")
            if any(chain in name for chain in CHAIN_BLACKLIST):
                continue
            rating = _extract_rating(p)
            if rating < 4.3:
                continue
            if max_price > 0:
                biz_ext = p.get("biz_ext", {})
                cost_raw = biz_ext.get("cost") if isinstance(biz_ext, dict) else None
                try:
                    if cost_raw and float(cost_raw) > max_price:
                        continue
                except (TypeError, ValueError):
                    pass
            filtered.append(p)

        filtered.sort(key=_extract_rating, reverse=True)
        if not filtered:
            return f"在【{target_city}】未找到评分 4.3 以上的“{specialty_keyword}”餐厅。"

        lines = [f"【{target_city}】高分地方特色美食（关键词：{specialty_keyword}）："]
        for idx, p in enumerate(filtered[:limit], 1):
            cat = p.get("type", "").split(";")[-1] or "特色餐饮"
            lines.append(
                f"{idx}. {p.get('name')} [评分：{_extract_rating(p)}分 | 人均：{_extract_cost(p)} | 类型：{cat}]\n"
                f"   位置：{target_city}{p.get('adname', '')}{p.get('address') or '详见地图'}"
            )

        output = "\n".join(lines)
        _set_cache(cache_key, output)
        return output


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
