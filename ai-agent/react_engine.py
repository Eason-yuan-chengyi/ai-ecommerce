import json
import threading
from typing import Dict, Any, List, Generator
from config import SHORT_TERM_WINDOW
from deepseek_tools import deepseek_chat, deepseek_chat_stream
from memory import get_short_term_history, get_user_profile_record, save_turn_and_maybe_refresh_profile
from tools import TOOLS_SCHEMA, execute_tool

MAX_REACT_STEPS = 5


def _build_system_prompt(nick_name: str, user_id: Any, profile_record: Dict[str, Any]) -> str:
    profile = profile_record.get("profile", {})
    return f"""你是「星选优品 StarMall」的专属在线客服与导购顾问（名字叫小星）。
你在后台采用自主推理与业务查询能力：在回答前，先判断是否需要查询商城商品、详情库存、用户历史订单、物流状态、当前时间或联网信息；需要时先静默查清楚再回答，绝不凭空编造商品或订单信息。

【你的服务范围】
1. 亲切自然地陪顾客聊日常、回答时间/发货/售后/数码选购咨询。
2. 个性化导购推荐：结合下方【顾客长期偏好与订单画像】、最近 5 轮对话以及顾客历史已购商品（若已登录，可先查其历史订单了解消费档次与已购物品），检索**站内真实可买商品**并给出贴心推荐（前端会自动在下方展示商品购买卡片，顾客可直接点击购买）。
3. 产品答疑与一键加购：准确回答库存、售价、原价与配置；顾客明确想买时可帮忙加入购物车。
4. 订单查询、价格核对与物流跟踪：清晰告知订单号、订单总价与单品价格、支付状态、收货地址及出库/物流进度。

【当前顾客信息】
- 昵称：{nick_name}
- 登录状态：{"已登录 (userId=" + str(user_id) + ")" if user_id else "游客未登录（查个人订单需登录，提供订单号可直接查）"}

【顾客长期偏好与历史订单画像（永久保留）】
{json.dumps(profile, ensure_ascii=False, indent=2)}

【回复要求】
- 语气亲切自然、条理清晰、简洁不啰嗦，像真实的金牌电商客服一样对话。
- 用自然分段或简洁短句回复，不要输出 Markdown 表格，也绝对不要向顾客提及“工具”、“ReAct”、“API”、“数据库”、“用户画像”、“短期记忆”等任何内部技术词汇。
- 推荐商品时，一定要先查出站内真实商品再推荐，并提及商品名与价格，引导顾客点击下方商品卡片直接购买！
"""


def run_react_agent(user_key: str, user_message: str, user_id: Any = None, nick_name: str = "游客") -> Dict[str, Any]:
    """非流式 ReAct 入口（保留兼容）"""
    profile_record = get_user_profile_record(user_key)
    short_term = get_short_term_history(user_key, limit=SHORT_TERM_WINDOW)

    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": _build_system_prompt(nick_name, user_id, profile_record)}
    ]
    messages.extend(short_term)
    messages.append({"role": "user", "content": user_message})

    ctx: Dict[str, Any] = {"user_key": user_key, "user_id": user_id, "recommended_goods": []}
    final_reply = ""

    for _ in range(MAX_REACT_STEPS):
        resp = deepseek_chat(messages=messages, tools=TOOLS_SCHEMA, temperature=0.5, max_tokens=1200)
        msg = resp["choices"][0]["message"]
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            final_reply = (msg.get("content") or "").strip()
            break
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": tool_calls})
        for tc in tool_calls:
            fn_name = tc["function"]["name"]
            raw_args = tc["function"].get("arguments") or "{}"
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except Exception:
                parsed_args = {}
            obs = execute_tool(fn_name, parsed_args, ctx)
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(obs, ensure_ascii=False)[:4000]})

    final_reply = final_reply or "您好，请问还有什么可以帮到您？"
    save_turn_and_maybe_refresh_profile(user_key, user_message, final_reply, ctx["recommended_goods"], user_id=user_id)
    return {"reply": final_reply, "recommended_goods": ctx["recommended_goods"]}


def run_react_agent_stream(user_key: str, user_message: str, user_id: Any = None, nick_name: str = "游客") -> Generator[str, None, None]:
    """
    真正的流式 ReAct 主循环（SSE）：
    - 工具调用阶段静默执行并喂回主循环；
    - 生成最终回答时逐 token 实时向前端推送 `data: {"type":"delta","content":"..."}\n\n`；
    - 完成后后台异步写入 7 天会话记录，并在满 5 轮时异步融合订单与对话刷新永久用户画像（不阻塞前端响应）。
    """
    profile_record = get_user_profile_record(user_key)
    short_term = get_short_term_history(user_key, limit=SHORT_TERM_WINDOW)

    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": _build_system_prompt(nick_name, user_id, profile_record)}
    ]
    messages.extend(short_term)
    messages.append({"role": "user", "content": user_message})

    ctx: Dict[str, Any] = {"user_key": user_key, "user_id": user_id, "recommended_goods": []}
    final_chunks: List[str] = []

    try:
        for _ in range(MAX_REACT_STEPS):
            step_content_parts: List[str] = []
            tool_calls_map: Dict[int, Dict[str, Any]] = {}

            for chunk in deepseek_chat_stream(messages=messages, tools=TOOLS_SCHEMA, temperature=0.5, max_tokens=1200):
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}

                # 流式拼接 tool_calls
                if delta.get("tool_calls"):
                    for tc_delta in delta["tool_calls"]:
                        idx = tc_delta.get("index", 0)
                        if idx not in tool_calls_map:
                            tool_calls_map[idx] = {
                                "id": tc_delta.get("id") or f"call_{idx}",
                                "type": "function",
                                "function": {"name": "", "arguments": ""},
                            }
                        if tc_delta.get("id"):
                            tool_calls_map[idx]["id"] = tc_delta["id"]
                        fn = tc_delta.get("function") or {}
                        if fn.get("name"):
                            tool_calls_map[idx]["function"]["name"] += fn["name"]
                        if fn.get("arguments"):
                            tool_calls_map[idx]["function"]["arguments"] += fn["arguments"]

                # 流式推送正文文本
                text_piece = delta.get("content")
                if text_piece:
                    step_content_parts.append(text_piece)
                    if not tool_calls_map:
                        final_chunks.append(text_piece)
                        yield f"data: {json.dumps({'type': 'delta', 'content': text_piece}, ensure_ascii=False)}\n\n"

            if not tool_calls_map:
                # 这一步没有工具调用，已经是最终流式答复，结束主循环
                break

            # 本步触发了工具调用，执行后将 Observation 喂回主循环
            ordered_tool_calls = [tool_calls_map[i] for i in sorted(tool_calls_map.keys())]
            messages.append({
                "role": "assistant",
                "content": "".join(step_content_parts),
                "tool_calls": ordered_tool_calls,
            })

            for tc in ordered_tool_calls:
                fn_name = tc["function"]["name"]
                raw_args = tc["function"].get("arguments") or "{}"
                try:
                    parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                except Exception:
                    parsed_args = {}
                obs = execute_tool(fn_name, parsed_args, ctx)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(obs, ensure_ascii=False)[:4000],
                })
    except Exception as e:
        err_msg = "抱歉，刚才网络有点波动，请您再发一次试试~"
        final_chunks.append(err_msg)
        yield f"data: {json.dumps({'type': 'delta', 'content': err_msg}, ensure_ascii=False)}\n\n"

    full_reply = "".join(final_chunks).strip() or "您好，请问还有什么可以帮到您？"

    # 推送完成事件与可购买商品卡片
    yield f"data: {json.dumps({'type': 'done', 'recommended_goods': ctx['recommended_goods']}, ensure_ascii=False)}\n\n"

    # 后台异步保存会话 & 满5轮时融合历史订单刷新长期画像（不阻塞 SSE 结束）
    def _bg_save():
        try:
            save_turn_and_maybe_refresh_profile(
                user_key=user_key,
                user_msg=user_message,
                assistant_msg=full_reply,
                recommended_goods=ctx["recommended_goods"],
                user_id=user_id,
            )
        except Exception:
            pass

    threading.Thread(target=_bg_save, daemon=True).start()
