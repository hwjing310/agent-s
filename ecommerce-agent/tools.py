import logging
from pydantic import ValidationError
from gateway import BusinessError
from schemas import Empty, HandoffArgs, OrderRef, Query, RequestRef, ReturnArgs


class ToolCatalog:
    def __init__(self, api, index):
        self.user = api.user
        self.definitions = {
            "search_products": ("查询当前商品价格库存和参数", Query,
                                lambda a: api.products(a.query)),
            "list_orders": ("列出当前登录用户的订单", Empty, lambda a: api.orders()),
            "get_order": ("查询当前用户的指定订单", OrderRef,
                          lambda a: api.order(a.order_id)),
            "get_logistics": ("查询当前用户订单的模拟物流", OrderRef,
                              lambda a: api.logistics(a.order_id)),
            "check_eligibility": ("由后端校验售后资格", OrderRef,
                                  lambda a: api.eligibility(a.order_id)),
            "search_knowledge": ("检索商品使用与店铺模拟政策资料", Query,
                                 lambda a: index.search(a.query)),
            "prepare_return": ("生成退货申请草稿，尚未提交", ReturnArgs,
                               lambda a: api.prepare(kind="return", **a.model_dump())),
            "prepare_handoff": ("生成待确认的人工工单草稿", HandoffArgs,
                                lambda a: api.prepare(kind="handoff", **a.model_dump())),
            "get_request_status": ("查询当前用户的售后或人工工单状态", RequestRef,
                                   lambda a: api.request_status(a.request_id))
        }
        self.schemas = [{"type": "function", "function": {
            "name": name, "description": spec[0],
            "parameters": spec[1].model_json_schema()
        }} for name, spec in self.definitions.items()]

    def run(self, name, arguments):
        if name not in self.definitions:
            return {"ok": False, "error": "未注册的工具"}
        _, model, handler = self.definitions[name]
        try:
            args = model.model_validate_json(arguments)
            return {"ok": True, "data": handler(args)}
        except ValidationError:
            return {"ok": False, "error": "工具参数不合法"}
        except BusinessError as exc:
            return {"ok": False, "status": exc.status, "error": exc.message}
        except Exception as exc:
            logging.error("tool_failed type=%s", type(exc).__name__)
            return {"ok": False, "error": "服务暂不可用，请稍后查询"}
