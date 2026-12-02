"""法条问答智能体 —— 后端服务（纯标准库，零第三方依赖）。

为什么不用 FastAPI：
本地环境装依赖反复出问题（镜像包版本、pydantic-core 二进制匹配等），
而这个作品本身不需要那么重；用标准库 http.server 起服务，任何环境都能跑，
云端部署也不会因为依赖版本炸掉。

安全设计：
- 模型密钥只从服务端环境变量读取，永远不会返回给前端；
- 先检索法条原文，再让模型基于原文作答，检索不到就明说，不许编；
- 提示词里强制要求每条结论标出条文号。
"""
import json
import os
import re
import socket
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from retriever import build_answer_fallback, detect_topics, load_articles, search  # noqa: E402

ARTICLES = load_articles()
STATIC = BASE / "static"

LLM_KEY = os.environ.get("LLM_API_KEY", "").strip()
LLM_BASE = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
LLM_MODEL = os.environ.get("LLM_MODEL", "deepseek-chat").strip()
PORT = int(os.environ.get("PORT", "8000"))

SYSTEM_RULES = """你是「民法典问答助手」，面向完全不懂法律的普通人。

硬性规则，任何情况下都不能违反：
1. 只能使用【可用法条】里给出的条文内容，绝对不许引用没给出的条文，不许编造条文号或内容；
2. 每条法律结论后面必须用【第X条】标出依据，X 必须来自给定的法条；
3. 如果给定法条不足以判断，就直说「现有法条不足以判断」，并说明还需要补充什么信息；
4. 用大白话解释，先给结论，再说依据，最后给可操作的建议；
5. 不要假装自己是律师；真正要打官司的事，提醒对方去咨询执业律师。"""


def http_post_json(url, payload, headers, timeout=90):
    data = json.dumps(payload).encode("utf8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf8"))


def call_llm(question, arts):
    ctx = "\n".join("%s：%s" % (a["num_cn"], a["text"]) for a in arts)
    user = "【可用法条】\n%s\n\n【用户问题】\n%s" % (ctx, question)
    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_RULES},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
        "max_tokens": 1200,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + LLM_KEY,
    }
    out = http_post_json(LLM_BASE + "/chat/completions", payload, headers)
    return out["choices"][0]["message"]["content"]


def answer(question, top_k=6):
    q = (question or "").strip()
    if not q:
        return {"answer": "请先说说你遇到的具体情况。", "sources": [], "grounded": False, "note": ""}

    arts, topics = search(q, ARTICLES, top_k)
    if not arts:
        return {
            "answer": "在《民法典》里没有检索到与这个问题直接相关的条文。"
                      "可能这个问题不归民法管，需要看别的法律（比如劳动争议看劳动法、"
                      "消费纠纷还可看消费者权益保护法）。",
            "sources": [],
            "grounded": False,
            "note": "未命中任何法条，未调用模型，避免编造。",
        }

    if not LLM_KEY:
        return {
            "answer": build_answer_fallback(q, arts, topics),
            "sources": arts,
            "grounded": True,
            "note": "当前未配置模型密钥，仅展示检索到的法条原文。",
        }

    try:
        text = call_llm(q, arts)
        # 校验：模型引用的条文号必须都在给定范围内
        allowed = {a["num_cn"] for a in arts}
        cited = set(re.findall(r"第[一二三四五六七八九十百零〇]+条", text))
        bad = cited - allowed
        note = ""
        if bad:
            note = "已拦截模型引用的无关条文：" + "、".join(sorted(bad)[:5])
            for b in bad:
                text = text.replace(b, "（未提供的条文）")
        return {"answer": text, "sources": arts, "grounded": True, "note": note}
    except Exception as e:
        return {
            "answer": build_answer_fallback(q, arts, topics),
            "sources": arts,
            "grounded": True,
            "note": "模型调用失败（%s），已降级为法条原文展示。" % type(e).__name__,
        }


MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf8")
        elif isinstance(body, str):
            body = body.encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send(204, b"")

    def do_GET(self):
        u = urlparse(self.path)
        path = u.path

        if path == "/api/health":
            return self._send(200, {
                "ok": True,
                "articles": len(ARTICLES),
                "llm_configured": bool(LLM_KEY),
                "model": LLM_MODEL if LLM_KEY else "",
            })

        if path == "/api/search":
            qs = parse_qs(u.query)
            q = (qs.get("q") or [""])[0]
            top_k = int((qs.get("top_k") or ["6"])[0])
            arts, topics = search(q, ARTICLES, top_k)
            return self._send(200, {"query": q, "topics": topics, "results": arts})

        m = re.match(r"^/api/articles/(\d+)$", path)
        if m:
            n = int(m.group(1))
            for a in ARTICLES:
                if a["num"] == n:
                    return self._send(200, a)
            return self._send(404, {"error": "没有这一条"})

        # 静态文件
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        target = (STATIC / rel).resolve()
        if not str(target).startswith(str(STATIC.resolve())) or not target.is_file():
            target = STATIC / "index.html"
        if target.is_file():
            ext = target.suffix.lower()
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", MIME.get(ext, "application/octet-stream"))
            self.send_header("Content-Length", str(len(data)))
            # 禁止缓存，保证改了前端立刻生效
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data)
            return
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/api/ask":
            return self._send(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            body = json.loads(raw.decode("utf8") or "{}")
        except Exception:
            return self._send(400, {"error": "请求格式不对"})

        q = (body.get("question") or "").strip()
        if len(q) > 1000:
            return self._send(400, {"error": "问题太长了，请精简一下"})
        result = answer(q, int(body.get("top_k") or 6))
        return self._send(200, result)


def serve():
    host = "0.0.0.0"
    srv = ThreadingHTTPServer((host, PORT), Handler)
    print("法条库载入：%d 条" % len(ARTICLES), flush=True)
    print("模型密钥：%s" % ("已配置" if LLM_KEY else "未配置（纯检索模式）"), flush=True)
    print("服务地址：http://127.0.0.1:%d" % PORT, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    serve()
