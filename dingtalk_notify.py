"""钉钉群机器人推送（贴吧签到专用）

读取环境变量:
    DINGTALK_WEBHOOK  完整 webhook 地址或仅 access_token
    DINGTALK_SECRET   加签密钥（SEC 开头，可选）

未配置 webhook 时 send_markdown 直接返回 False，不影响签到主流程。
"""

import base64
import hashlib
import hmac
import logging
import os
import time
from urllib.parse import quote

import requests

logger = logging.getLogger(__name__)

# 钉钉 markdown text 有长度限制，这里留余量
MAX_CONTENT_BYTES = 4000


def get_config():
    webhook = os.environ.get("DINGTALK_WEBHOOK", "").strip()
    secret = os.environ.get("DINGTALK_SECRET", "").strip()
    return webhook, secret


def send_markdown(content: str, webhook=None, secret=None) -> bool:
    """把 markdown 内容推送到钉钉群机器人。

    Args:
        content: markdown 文本
        webhook: 可选，完整 webhook URL 或 access_token；不传则从环境变量读
        secret: 可选，加签密钥；不传则从环境变量读

    Returns:
        是否推送成功。未配置或网络异常返回 False，不抛异常。
    """
    env_webhook, env_secret = get_config()
    webhook = (webhook or "").strip() or env_webhook
    secret = (secret or "").strip() or env_secret

    if not webhook or webhook.upper() in ("NO", "NONE"):
        logger.info("未配置 DINGTALK_WEBHOOK，跳过钉钉推送")
        return False

    url = webhook if webhook.startswith("http") else \
        f"https://oapi.dingtalk.com/robot/send?access_token={webhook}"
    if secret and secret.upper() not in ("NO", "NONE"):
        timestamp = str(round(time.time() * 1000))
        string_to_sign = f"{timestamp}\n{secret}"
        hmac_code = hmac.new(
            secret.encode("utf-8"), string_to_sign.encode("utf-8"),
            digestmod=hashlib.sha256,
        ).digest()
        sign = quote(base64.b64encode(hmac_code).decode("utf-8"))
        url = f"{url}{'&' if '?' in url else '?'}timestamp={timestamp}&sign={sign}"

    encoded = content.encode("utf-8")
    if len(encoded) > MAX_CONTENT_BYTES:
        content = encoded[:MAX_CONTENT_BYTES].decode("utf-8", "ignore")
        logger.warning("推送内容超过长度限制，已截断")

    title = "贴吧签到结果"
    for line in content.splitlines():
        if line.strip().startswith("#"):
            title = line.strip().lstrip("#").strip()[:20] or title
            break
    payload = {"msgtype": "markdown", "markdown": {"title": title, "text": content}}

    try:
        resp = requests.post(url, json=payload, timeout=10)
        data = resp.json()
        if resp.status_code == 200 and data.get("errcode") == 0:
            logger.info("钉钉推送成功")
            return True
        logger.error("钉钉推送失败: errcode=%s errmsg=%s",
                     data.get("errcode"), data.get("errmsg"))
    except Exception as e:
        logger.error("钉钉推送异常: %s", e)
    return False
