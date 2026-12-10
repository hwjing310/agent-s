import logging
from time import perf_counter


class BusinessError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


class Gateway:
    def __init__(self, client):
        self.client = client
        self.user = self.call("GET", "/me")["user_id"]

    def call(self, method, path, **kwargs):
        start = perf_counter()
        response = self.client.request(method, path, **kwargs)
        logging.info("business_api status=%s seconds=%.3f",
                     response.status_code, perf_counter() - start)
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail")
            except ValueError:
                detail = None
            message = detail[:160] if isinstance(detail, str) else "业务请求参数不合法"
            raise BusinessError(response.status_code, message)
        return response.json()

    def products(self, query):
        return self.call("GET", "/products", params={"q": query})

    def orders(self):
        return self.call("GET", "/orders")

    def order(self, order_id):
        return self.call("GET", f"/orders/{order_id}")

    def logistics(self, order_id):
        return self.call("GET", f"/orders/{order_id}/logistics")

    def eligibility(self, order_id):
        return self.call("GET", f"/orders/{order_id}/eligibility")

    def prepare(self, **data):
        return self.call("POST", "/drafts", json=data)

    def drafts(self):
        return self.call("GET", "/drafts")

    def draft(self, draft_id):
        return self.call("GET", f"/drafts/{draft_id}")

    def confirm(self, draft_id):
        # 此方法仅供明确确认按钮使用，绝不注册为模型工具。
        return self.call("POST", f"/drafts/{draft_id}/confirm",
                         headers={"Idempotency-Key": draft_id})

    def requests(self):
        return self.call("GET", "/requests")

    def request_status(self, request_id):
        return self.call("GET", f"/requests/{request_id}")
