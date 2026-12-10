import os
import uuid
from datetime import datetime, timezone
import httpx
import streamlit as st
from dotenv import load_dotenv
from langgraph.checkpoint.sqlite import SqliteSaver
from agent import ask, build_graph, thread_key
from gateway import BusinessError, Gateway
from runtime import FRONT, ROOT, LiveModel, make_index
from tools import ToolCatalog

load_dotenv(ROOT / ".env")
st.set_page_config(page_title="电商智能客服")
st.title("电商智能客服 Agent")
st.caption("模拟店铺。售后申请待审核，不执行退款；人工工单仅登记到本地队列。")
if "token" not in st.session_state:
    token = st.text_input("演示客户令牌", type="password")
    if st.button("登录"):
        st.session_state["token"] = token
        st.rerun()
    st.stop()


@st.cache_resource
def public_knowledge():
    # 只缓存店铺公开资料，禁止缓存含客户令牌的Gateway。
    return make_index()


with httpx.Client(base_url=os.getenv("API_BASE", "http://127.0.0.1:8000"),
                  headers={"Authorization": "Bearer " + st.session_state["token"]},
                  timeout=10.0) as client:
    try:
        api = Gateway(client)
    except (BusinessError, httpx.HTTPError):
        st.error("登录失败或业务服务不可用，请检查令牌与服务。")
        if st.button("返回登录"):
            st.session_state.clear()
            st.rerun()
        st.stop()
    st.sidebar.write("当前客户：", api.user)
    session = st.session_state.setdefault("session", uuid.uuid4().hex)
    if st.sidebar.button("新建会话"):
        st.session_state["session"] = uuid.uuid4().hex
        st.rerun()
    if st.sidebar.button("退出登录"):
        st.session_state.clear()
        st.rerun()
    with st.sidebar.expander("我的已提交申请"):
        try:
            st.write(api.requests())
        except (BusinessError, httpx.HTTPError):
            st.warning("申请列表暂不可用，请稍后刷新。")
    catalog = ToolCatalog(api, public_knowledge())
    with SqliteSaver.from_conn_string(str(FRONT / "sessions.db")) as saver:
        graph = build_graph(LiveModel(), catalog, saver)
        config = {"configurable": {"thread_id": thread_key(api.user, session)}}
        state = graph.get_state(config).values
        for row in state.get("messages", []):
            if row["role"] in {"user", "assistant"} and not row.get("tool_calls"):
                with st.chat_message(row["role"]):
                    st.write(row.get("content", ""))
        with st.expander("最近一轮业务回执与检索证据"):
            st.write(state.get("receipts", []))
        question = st.chat_input("商品咨询、订单物流、故障或售后", max_chars=2000)
        if question:
            try:
                ask(graph, catalog, session, question)
            except ValueError as exc:
                st.warning(str(exc))
            except Exception:
                st.error("会话服务暂不可用，请稍后重试。")
            else:
                st.rerun()
    st.subheader("待确认草稿")
    try:
        pending = api.drafts()
    except (BusinessError, httpx.HTTPError):
        st.warning("草稿列表暂不可用，本次不提供提交按钮。")
        pending = []
    for item in pending:
        if item["status"] != "prepared":
            continue
        try:
            draft = api.draft(item["id"])
        except (BusinessError, httpx.HTTPError):
            st.warning("草稿读取失败，请稍后刷新。")
            continue
        snapshot = draft["snapshot"]
        with st.expander("核对草稿 " + draft["id"]):
            st.write(snapshot)
            if snapshot["kind"] == "return":
                cents = snapshot["amount_cents"]
                st.write(f"申请金额待审核：{cents // 100}.{cents % 100:02d}元 CNY")
                st.write("有效期至：", datetime.fromtimestamp(
                    draft["expires_at"], timezone.utc).isoformat())
            checked = st.checkbox("我已核对订单、原因、内容与金额", key="check_" + draft["id"])
            expired = int(datetime.now(timezone.utc).timestamp()) >= draft["expires_at"]
            if expired:
                st.warning("草稿已过期，请重新生成。")
            if st.button("确认提交此草稿", key="send_" + draft["id"],
                         disabled=not checked or expired):
                try:
                    receipt = api.confirm(draft["id"])
                    st.session_state["receipt"] = receipt
                    st.rerun()
                except BusinessError as exc:
                    st.error(exc.message)
                except httpx.HTTPError:
                    st.warning("提交结果未确认。请查看我的申请，或对同一草稿重试。")
    if "receipt" in st.session_state:
        st.success("最近一次已登记申请，等待审核或人工处理。")
        st.write(st.session_state["receipt"])
