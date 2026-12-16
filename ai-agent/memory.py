import json
import sqlite3
import requests
from datetime import datetime, timedelta
from typing import Dict, Any, List, Tuple, Optional
from config import DB_PATH, SHORT_TERM_WINDOW, JAVA_MALL_BASE_URL
from deepseek_tools import deepseek_chat

SESSION_RETENTION_DAYS = 7


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    # 会话历史表（登录用户保存 7 天用于界面恢复；LLM 短期记忆严格只取最近 5 轮，更早的融合进长期画像）
    cur.execute("""
        CREATE TABLE IF NOT EXISTS short_term_memory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_key TEXT NOT NULL,
            user_msg TEXT NOT NULL,
            assistant_msg TEXT NOT NULL,
            goods_json TEXT DEFAULT '[]',
            fused INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)
    # 兼容旧库：若缺少 goods_json 或 fused 字段则动态补齐
    cur.execute("PRAGMA table_info(short_term_memory)")
    cols = {row[1] for row in cur.fetchall()}
    if "goods_json" not in cols:
        cur.execute("ALTER TABLE short_term_memory ADD COLUMN goods_json TEXT DEFAULT '[]'")
    if "fused" not in cols:
        cur.execute("ALTER TABLE short_term_memory ADD COLUMN fused INTEGER NOT NULL DEFAULT 0")

    # 长期记忆表（永久保留：包含兴趣偏好、品牌、预算、历史订单摘要等）
    cur.execute("""
        CREATE TABLE IF NOT EXISTS user_profile (
            user_key TEXT PRIMARY KEY,
            profile_json TEXT NOT NULL,
            total_turns INTEGER NOT NULL DEFAULT 0,
            last_refreshed_turn INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def _prune_expired_sessions():
    """清理超过 7 天的历史会话记录（长期用户画像 user_profile 永久保留）"""
    cutoff = (datetime.now() - timedelta(days=SESSION_RETENTION_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("DELETE FROM short_term_memory WHERE created_at < ?", (cutoff,))
    conn.commit()
    conn.close()


def get_short_term_history(user_key: str, limit: int = SHORT_TERM_WINDOW) -> List[Dict[str, str]]:
    """LLM 短期记忆：严格只取最近 5 轮对话上下文，太前面的不进上下文（已融合进画像）"""
    _prune_expired_sessions()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "SELECT user_msg, assistant_msg FROM short_term_memory WHERE user_key = ? ORDER BY id DESC LIMIT ?",
        (user_key, limit),
    )
    rows = cur.fetchall()
    conn.close()
    rows.reverse()
    messages: List[Dict[str, str]] = []
    for u_msg, a_msg in rows:
        messages.append({"role": "user", "content": u_msg})
        messages.append({"role": "assistant", "content": a_msg})
    return messages


def get_display_history(user_key: str, limit: int = 20) -> List[Dict[str, Any]]:
    """获取登录用户近 7 天内的前端展示会话记录"""
    _prune_expired_sessions()
    if not user_key.startswith("user_"):
        return []
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "SELECT user_msg, assistant_msg, goods_json, created_at FROM short_term_memory WHERE user_key = ? ORDER BY id DESC LIMIT ?",
        (user_key, limit),
    )
    rows = cur.fetchall()
    conn.close()
    rows.reverse()
    result = []
    for u_msg, a_msg, goods_json, created_at in rows:
        try:
            goods = json.loads(goods_json or "[]")
        except Exception:
            goods = []
        result.append({
            "user_msg": u_msg,
            "assistant_msg": a_msg,
            "recommended_goods": goods,
            "created_at": created_at,
        })
    return result


def get_user_profile_record(user_key: str) -> Dict[str, Any]:
    """获取永久保留的长期记忆（用户画像，含偏好与历史订单记忆）"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "SELECT profile_json, total_turns, last_refreshed_turn, updated_at FROM user_profile WHERE user_key = ?",
        (user_key,),
    )
    row = cur.fetchone()
    conn.close()
    if not row:
        return {
            "profile": {
                "interests": [],
                "preferred_brands": [],
                "budget_range": "未知",
                "shopping_style": "待观察",
                "order_history_summary": "暂无已购订单记录",
                "recent_needs": "",
                "summary": "新访客",
            },
            "total_turns": 0,
            "last_refreshed_turn": 0,
            "updated_at": "",
            "short_term_window": SHORT_TERM_WINDOW,
        }
    try:
        profile = json.loads(row[0])
    except Exception:
        profile = {"summary": row[0]}
    return {
        "profile": profile,
        "total_turns": row[1],
        "last_refreshed_turn": row[2],
        "updated_at": row[3],
        "short_term_window": SHORT_TERM_WINDOW,
    }


def _fetch_user_orders_summary(user_id: Optional[int]) -> str:
    if not user_id:
        return ""
    try:
        r = requests.get(f"{JAVA_MALL_BASE_URL}/api/internal/agent/orders/user/{user_id}", timeout=5)
        if r.status_code != 200:
            return ""
        data = r.json()
        orders = data.get("orders") or []
        if not orders:
            return "暂无历史订单"
        lines = []
        for o in orders[:5]:
            items = o.get("newBeeMallOrderItemVOS") or []
            item_names = ", ".join(f"{it.get('goodsName', '')}(¥{it.get('sellingPrice', 0)})" for it in items)
            lines.append(f"订单{o.get('orderNo')} | 总价¥{o.get('totalPrice')} | 状态:{o.get('orderStatusString')} | 商品:{item_names}")
        return "\n".join(lines)
    except Exception:
        return ""


def save_turn_and_maybe_refresh_profile(
    user_key: str,
    user_msg: str,
    assistant_msg: str,
    recommended_goods: Optional[List[Dict[str, Any]]] = None,
    user_id: Optional[int] = None,
) -> Tuple[Dict[str, Any], bool]:
    """
    保存一轮会话（登录用户保留 7 天）；
    每当累计满 5 轮（或存在超出最近 5 轮的未融合早期对话），自动将早期对话 + 历史订单融合进长期用户画像！
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    goods_str = json.dumps(recommended_goods or [], ensure_ascii=False)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO short_term_memory (user_key, user_msg, assistant_msg, goods_json, fused, created_at) VALUES (?, ?, ?, ?, 0, ?)",
        (user_key, user_msg, assistant_msg, goods_str, now),
    )
    cur.execute("SELECT total_turns FROM user_profile WHERE user_key = ?", (user_key,))
    row = cur.fetchone()
    if not row:
        total_turns = 1
        default_profile = {
            "interests": [],
            "preferred_brands": [],
            "budget_range": "未知",
            "shopping_style": "待观察",
            "order_history_summary": "暂无已购订单记录",
            "recent_needs": "",
            "summary": "新访客",
        }
        cur.execute(
            "INSERT INTO user_profile (user_key, profile_json, total_turns, last_refreshed_turn, updated_at) VALUES (?, ?, ?, 0, ?)",
            (user_key, json.dumps(default_profile, ensure_ascii=False), total_turns, now),
        )
    else:
        total_turns = row[0] + 1
        cur.execute(
            "UPDATE user_profile SET total_turns = ?, updated_at = ? WHERE user_key = ?",
            (total_turns, now, user_key),
        )
    conn.commit()
    conn.close()

    refreshed = False
    if total_turns % SHORT_TERM_WINDOW == 0:
        refresh_user_profile(user_key, user_id=user_id)
        refreshed = True

    return get_user_profile_record(user_key), refreshed


def refresh_user_profile(user_key: str, user_id: Optional[int] = None) -> Dict[str, Any]:
    """将近期对话（及超出 5 轮滑窗的早期对话）+ 用户真实历史订单融合进永久保存的长期用户画像"""
    current = get_user_profile_record(user_key)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "SELECT id, user_msg, assistant_msg FROM short_term_memory WHERE user_key = ? AND fused = 0 ORDER BY id ASC LIMIT 20",
        (user_key,),
    )
    rows = cur.fetchall()
    conn.close()
    if not rows:
        return current

    convo_text = "\n".join(f"用户: {u}\n客服: {a[:260]}" for _, u, a in rows)
    order_text = _fetch_user_orders_summary(user_id)

    prompt = f"""你是电商用户画像专家。请将【旧用户画像】、【新增对话】以及【用户历史订单】融合，输出更新后的 JSON 用户画像（永久保留，后续将用于精准商品推荐与客服服务）。
要求：只输出合法 JSON，不要 markdown 代码块，必须包含以下字段：
- interests: 字符串数组（用户兴趣品类）
- preferred_brands: 字符串数组（偏好品牌）
- budget_range: 字符串（预算区间）
- shopping_style: 字符串（购物风格）
- order_history_summary: 字符串（凝练总结用户买过的商品、消费档次及关注订单）
- recent_needs: 字符串（近期明确购买需求）
- summary: 字符串（一句话精准画像，指导后续推荐）

【旧用户画像】：
{json.dumps(current['profile'], ensure_ascii=False)}

【用户历史订单】：
{order_text or "未登录或暂无订单"}

【新增对话】：
{convo_text}
"""
    try:
        res = deepseek_chat(messages=[{"role": "user", "content": prompt}], temperature=0.2, max_tokens=500)
        raw = res["choices"][0]["message"]["content"].strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        new_profile = json.loads(raw)
    except Exception:
        new_profile = current["profile"]

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    max_id = rows[-1][0]
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "UPDATE short_term_memory SET fused = 1 WHERE user_key = ? AND id <= ?",
        (user_key, max_id),
    )
    cur.execute(
        """
        INSERT INTO user_profile (user_key, profile_json, total_turns, last_refreshed_turn, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(user_key) DO UPDATE SET
            profile_json = excluded.profile_json,
            last_refreshed_turn = user_profile.total_turns,
            updated_at = excluded.updated_at
        """,
        (user_key, json.dumps(new_profile, ensure_ascii=False), current["total_turns"], current["total_turns"], now),
    )
    conn.commit()
    conn.close()
    return get_user_profile_record(user_key)
