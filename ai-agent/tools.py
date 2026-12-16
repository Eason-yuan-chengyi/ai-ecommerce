import requests
from datetime import datetime
from typing import Dict, Any, List
from config import JAVA_MALL_BASE_URL
from deepseek_tools import deepseek_web_search

WEEKDAYS_ZH = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

TOOLS_SCHEMA: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "查询当前精确的日期、时间、星期和时段问候（如用户问现在几点、今天星期几、什么时候发货等时调用）。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_mall_goods",
            "description": "在星选优品商城站内搜索真实可购买的商品，支持关键词和价格区间筛选。凡是给用户推荐商品前，必须优先调用此工具或 get_hot_recommendations 确保推荐的商品用户真能买到！",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "搜索关键词，例如：手机、iPhone、华为、耳机、MacBook、口红、靠枕、卫衣"},
                    "minPrice": {"type": "integer", "description": "最低价格（元），可选"},
                    "maxPrice": {"type": "integer", "description": "最高价格（元），可选"},
                    "limit": {"type": "integer", "description": "返回商品条数，默认4，最多6"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_goods_detail",
            "description": "根据商品ID查询该商品的详细配置、售价、原价、库存数量和上下架状态，用于回答具体产品问题。",
            "parameters": {
                "type": "object",
                "properties": {
                    "goodsId": {"type": "integer", "description": "商品ID，例如 10700、10742、10159"},
                },
                "required": ["goodsId"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_hot_recommendations",
            "description": "获取星选优品商城首页的热销爆款、新品首发和精选推荐商品池，用于结合用户画像进行个性化好物推荐。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_user_orders",
            "description": "查询当前登录用户的历史订单列表（包含订单号、金额、订单状态、下单时间）。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "track_order_status",
            "description": "根据订单号精确查询并跟踪订单的支付状态、配货/出库/物流状态、收货地址和商品明细。",
            "parameters": {
                "type": "object",
                "properties": {
                    "orderNo": {"type": "string", "description": "订单号，例如 15688187285123775"},
                },
                "required": ["orderNo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_to_cart",
            "description": "当用户明确要求把某款商品加入购物车时调用此工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "goodsId": {"type": "integer", "description": "要加入购物车的商品ID"},
                    "goodsCount": {"type": "integer", "description": "购买数量，默认1"},
                },
                "required": ["goodsId"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "调用 DeepSeek 联网搜索引擎查询实时外部资讯（例如最新数码评测、机型参数对比、实时新闻、天气或百科知识）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索查询词"},
                    "count": {"type": "integer", "description": "返回结果条数，默认4"},
                },
                "required": ["query"],
            },
        },
    },
]


def _collect_goods(ctx: Dict[str, Any], items: List[Dict[str, Any]], max_keep: int = 4):
    seen = {g["goodsId"] for g in ctx["recommended_goods"]}
    for g in items:
        gid = g.get("goodsId")
        if gid and gid not in seen and len(ctx["recommended_goods"]) < max_keep:
            seen.add(gid)
            ctx["recommended_goods"].append({
                "goodsId": gid,
                "goodsName": g.get("goodsName", ""),
                "goodsIntro": g.get("goodsIntro", ""),
                "goodsCoverImg": g.get("goodsCoverImg", ""),
                "sellingPrice": g.get("sellingPrice", 0),
                "detailUrl": g.get("detailUrl", f"/goods/detail/{gid}"),
            })


def execute_tool(name: str, args: Dict[str, Any], ctx: Dict[str, Any]) -> Dict[str, Any]:
    """统一工具调度器：把 Python Agent 的工具调用路由到 Java 电商后端或 DeepSeek 工具 API"""
    try:
        if name == "get_current_time":
            now = datetime.now()
            hour = now.hour
            period = "早上好" if hour < 11 else ("中午好" if hour < 14 else ("下午好" if hour < 18 else "晚上好"))
            return {
                "datetime": now.strftime("%Y-%m-%d %H:%M:%S"),
                "date": now.strftime("%Y年%m月%d日"),
                "time": now.strftime("%H:%M:%S"),
                "weekday": WEEKDAYS_ZH[now.weekday()],
                "greeting": period,
            }

        if name == "search_mall_goods":
            params: Dict[str, Any] = {
                "keyword": args.get("keyword", ""),
                "limit": min(int(args.get("limit", 4) or 4), 6),
            }
            if args.get("minPrice") is not None:
                params["minPrice"] = int(args["minPrice"])
            if args.get("maxPrice") is not None:
                params["maxPrice"] = int(args["maxPrice"])
            r = requests.get(f"{JAVA_MALL_BASE_URL}/api/internal/agent/goods/search", params=params, timeout=10)
            r.raise_for_status()
            data = r.json()
            _collect_goods(ctx, data.get("items", []), max_keep=4)
            return data

        if name == "get_goods_detail":
            gid = int(args["goodsId"])
            r = requests.get(f"{JAVA_MALL_BASE_URL}/api/internal/agent/goods/{gid}", timeout=10)
            r.raise_for_status()
            data = r.json()
            if data.get("found"):
                _collect_goods(ctx, [data], max_keep=4)
            return data

        if name == "get_hot_recommendations":
            r = requests.get(f"{JAVA_MALL_BASE_URL}/api/internal/agent/goods/hot", timeout=10)
            r.raise_for_status()
            data = r.json()
            _collect_goods(ctx, data.get("items", [])[:4], max_keep=4)
            return data

        if name == "query_user_orders":
            uid = ctx.get("user_id")
            if not uid:
                return {
                    "logged_in": False,
                    "message": "用户当前未登录商城账号。请提示用户先点击右上角登录，或者直接提供订单号（例如测试订单号 15689089426956979）由我直接帮其追踪。",
                }
            r = requests.get(f"{JAVA_MALL_BASE_URL}/api/internal/agent/orders/user/{uid}", timeout=10)
            r.raise_for_status()
            return r.json()

        if name == "track_order_status":
            order_no = str(args.get("orderNo", "")).strip()
            r = requests.get(
                f"{JAVA_MALL_BASE_URL}/api/internal/agent/orders/track",
                params={"orderNo": order_no},
                timeout=10,
            )
            r.raise_for_status()
            return r.json()

        if name == "add_to_cart":
            uid = ctx.get("user_id")
            if not uid:
                return {"success": False, "message": "请先登录商城账号，登录后我就可以帮您一键加入购物车！"}
            payload = {
                "userId": uid,
                "goodsId": int(args["goodsId"]),
                "goodsCount": int(args.get("goodsCount", 1) or 1),
            }
            r = requests.post(f"{JAVA_MALL_BASE_URL}/api/internal/agent/cart/add", json=payload, timeout=10)
            r.raise_for_status()
            return r.json()

        if name == "web_search":
            return deepseek_web_search(query=str(args.get("query", "")), count=int(args.get("count", 4) or 4))

        return {"error": f"未知工具: {name}"}
    except Exception as e:
        return {"error": f"工具 {name} 执行异常: {str(e)}"}
