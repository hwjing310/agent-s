import json
import os
from getpass import getpass
import httpx
from dotenv import load_dotenv
from gateway import Gateway
from runtime import ROOT

if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    token = getpass("输入Alice演示令牌：")
    with httpx.Client(base_url=os.getenv("API_BASE", "http://127.0.0.1:8000"),
                      headers={"Authorization": "Bearer " + token}, timeout=10) as client:
        api = Gateway(client)
        print("当前用户：", api.user)
        print("订单：", api.orders())
        draft = api.prepare(kind="return", order_id="A100", reason="defect",
                            summary="耳机左耳无声，重新配对仍无效")
        print(json.dumps(draft, ensure_ascii=False, indent=2))
        if input("核对后输入CONFIRM提交，否则仅保留草稿：") == "CONFIRM":
            print(api.confirm(draft["id"]))
        else:
            print("尚未提交。")
