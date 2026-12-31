"""Loopback-only OpenAI compatible model client. No redirects, proxies or body logs."""
from http.client import HTTPConnection
from contextlib import contextmanager
import json


@contextmanager
def post(port, path, payload):
    if not 1 <= port <= 65535:
        raise ValueError("Invalid local port")
    conn = HTTPConnection("127.0.0.1", port, timeout=180)
    try:
        conn.request("POST", path, body=json.dumps(payload).encode(),
                     headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Local service returned HTTP {response.status}")
        yield response
    finally:
        conn.close()


def completion(port, request):
    with post(port, "/v1/chat/completions", request) as response:
        data = response.read(4_194_305)
        if len(data) > 4_194_304:
            raise ValueError("Local reply too large")
        return json.loads(data)["choices"][0]


def ask(text, *, heavy=False, port=None, model=None):
    # Never silently replay a partially delivered turn against another worker.
    args = {"model": model or ("reason" if heavy else "chat"),
            "messages": [{"role": "user", "content": text}],
            "max_tokens": 1024 if heavy else 120, "stream": False,
            "chat_template_kwargs": ({"reasoning_effort": "high", "preserve_thinking": False}
                                     if heavy else {"enable_thinking": False})}
    if heavy:
        args.update(temperature=0.2, top_p=0.9, top_k=20)
    choice = completion(port if port is not None else (8082 if heavy else 8081), args)
    if choice.get("finish_reason") != "stop" or choice["message"].get("tool_calls"):
        raise ValueError("Expected one complete text reply")
    answer = choice["message"].get("content")
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("Empty local reply")
    return answer.strip()


def speech(text, port=8083):
    """Yield 320 ms blocks of 24 kHz signed mono PCM, with a final partial block."""
    with post(port, "/v1/audio/speech", dict(input=text, response_format="pcm",
                                            call_stream=True)) as response:
        if response.getheader("X-Sample-Rate") != "24000":
            raise ValueError("Expected a 24 kHz local speech endpoint")
        while buf := response.read(15360):
            if len(buf) % 2:
                raise ValueError("Incomplete PCM sample")
            yield buf
