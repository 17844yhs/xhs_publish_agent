"""
小红书笔记发布工具。

使用 Playwright 驱动签名引擎 + xhs 库调用 API，实现图文笔记的一键发布。
"""
import os
import re
import sys
import json as _json
import asyncio
import tempfile

import requests
from xhs import XhsClient
from xhs.help import sign as _builtin_sign
from playwright.sync_api import sync_playwright


class PlaywrightSigner:
    """签名辅助类，用来绕过小红书签名风控。"""

    def __init__(self, a1: str, web_session: str):
        self.a1 = a1
        self.web_session = web_session

        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(headless=True)
        self.context = self.browser.new_context(
            viewport={"width": 1280, "height": 800},
            locale="zh-CN",
        )
        self.context.add_cookies([
            {"name": "a1", "value": a1, "domain": ".xiaohongshu.com", "path": "/"},
            {"name": "web_session", "value": web_session, "domain": ".xiaohongshu.com", "path": "/"},
        ])
        self.page = self.context.new_page()
        self.page.goto(
            "https://www.xiaohongshu.com",
            wait_until="networkidle",
            timeout=30000,
        )
        # 等待签名函数加载就绪
        try:
            self.page.wait_for_function(
                "window._webmsxyw != null && typeof window._webmsxyw === 'function'",
                timeout=20000,
            )
        except Exception:
            pass

    def sign(self, uri: str, data=None, a1: str = "", web_session: str = ""):
        """
        生成 x-s 签名。

        策略：
        - /upload 相关接口：JS 新版签名 + builtin 兜底
        - note 发布接口（/web_api/sns/v2/note）：必须用 builtin 旧版签名
          原因：_webmsxyw 对 note 返回的是 2025 年新版签名格式（XYW_前缀的 JWT），
                但 /web_api/sns/v2/note 端点只接受旧版签名，JS 签名会返回 406
        """
        # note 发布必须用内置签名
        if "/web_api/sns/v2/note" in uri:
            fallback_data = data if isinstance(data, dict) else None
            try:
                return _builtin_sign(uri, fallback_data, a1=self.a1)
            except Exception:
                return {}

        # 其他接口：JS 签名优先
        if isinstance(data, dict):
            js_data_arg = _json.dumps(data, separators=(",", ":"))
        elif isinstance(data, str):
            js_data_arg = data
        else:
            js_data_arg = '""'

        safe_uri = uri.replace("\\", "\\\\").replace("'", "\\'")

        raw = None
        try:
            raw = self.page.evaluate(
                f"(window._webmsxyw || function(){{}})('{safe_uri}', {js_data_arg})"
            )
        except Exception:
            pass

        if raw and isinstance(raw, dict):
            return {str(k).lower(): str(v) for k, v in raw.items()}

        # JS 失败则用 builtin 兜底
        fallback_data = data if isinstance(data, dict) else None
        try:
            return _builtin_sign(uri, fallback_data, a1=self.a1)
        except Exception:
            return {}

    def close(self):
        try:
            self.browser.close()
        except Exception:
            pass
        try:
            self.playwright.stop()
        except Exception:
            pass


def download_image_to_temp(url: str) -> str | None:
    """
    下载网络图片到系统临时文件。

    小红书的 SDK 发笔记时，只接受本地电脑上的图片路径，
    不接受网页 URL，所以必须先把阿里云 OSS 上的图下载到本地。
    """
    try:
        resp = requests.get(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                )
            },
            stream=True,
            timeout=15,
        )
        resp.raise_for_status()

        # 根据 Content-Type 获取文件后缀
        content_type = resp.headers.get("Content-Type", "").split(";")[0].strip()
        ext_map = {
            "image/jpeg": ".jpg",
            "image/jpg": ".jpg",
            "image/png": ".png",
            "image/gif": ".gif",
            "image/webp": ".webp",
            "image/bmp": ".bmp",
        }
        ext = ext_map.get(content_type.lower())

        # 如果 Content-Type 无法匹配，则从 URL 路径推断扩展名
        if not ext:
            m = re.search(r"\.([a-zA-Z]{3,4})$", url.split("?")[0])
            ext = f".{m.group(1).lower()}" if m else ".jpg"

        # 兜底：确保扩展名合法
        if ext not in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"):
            ext = ".jpg"

        # 写入临时文件
        # 1. 创建临时文件，获取文件描述符和路径
        fd, temp_path = tempfile.mkstemp(suffix=ext)
        # 2. 用文件描述符打开文件，并写入文件
        with os.fdopen(fd, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)

        return temp_path
    except Exception:
        return None


def publish_xhs_note(
    a1: str,
    web_session: str,
    title: str,
    content: str,
    image_urls,
) -> dict:
    """
    发布一篇图文笔记到小红书。

    参数
    ----
    a1 : str
        小红书 cookie a1
    web_session : str
        小红书 cookie web_session
    title : str
        笔记标题
    content : str
        笔记正文
    image_urls : list[str]
        图片 URL 列表

    返回
    ----
    dict : {"success": bool, "msg": str, "note_url": str | None, "data": dict | None}
    """
    # Playwright 是同步 API，在 FastAPI（异步）环境下容易冲突。
    # Windows 下需要 ProactorEventLoop 策略来避免线程冲突
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    try:
        asyncio.set_event_loop(asyncio.new_event_loop())
    except Exception:
        pass

    # 标准化 image_urls 为列表
    if isinstance(image_urls, str):
        image_urls = [image_urls]
    if not image_urls:
        return {"success": False, "msg": "图片 URL 不能为空", "note_url": None, "data": None}

    # 1. 启动签名引擎
    try:
        signer = PlaywrightSigner(a1, web_session)
    except Exception as e:
        return {"success": False, "msg": f"签名引擎启动失败: {repr(e)}", "note_url": None, "data": None}

    # 2. 初始化小红书客户端
    cookie = f"a1={a1}; web_session={web_session};"
    try:
        client = XhsClient(cookie, sign=signer.sign)
    except Exception as e:
        signer.close()
        return {"success": False, "msg": f"客户端初始化失败: {repr(e)}", "note_url": None, "data": None}

    # 3. 下载图片到临时文件
    temp_paths: list[str] = []
    for url in image_urls:
        path = download_image_to_temp(url)
        if not path:
            # 下载失败，清理已下载的临时文件后返回
            for p in temp_paths:
                try:
                    os.remove(p)
                except Exception:
                    pass
            signer.close()
            return {"success": False, "msg": f"图片下载失败: {url}", "note_url": None, "data": None}
        temp_paths.append(path)

    # 4. 发布笔记
    try:
        note_info = client.create_image_note(title=title, desc=content, files=temp_paths)
        note_id = note_info.get("id", "") or ""
        note_url = f"https://www.xiaohongshu.com/explore/{note_id}" if note_id else ""
        return {
            "success": True,
            "msg": "发布成功",
            "note_url": note_url,
            "data": note_info,
        }
    except Exception as e:
        return {"success": False, "msg": f"发布过程报错: {repr(e)}", "note_url": None, "data": None}
    finally:
        signer.close()
        # 清理临时文件
        for p in temp_paths:
            try:
                os.remove(p)
            except Exception:
                pass

