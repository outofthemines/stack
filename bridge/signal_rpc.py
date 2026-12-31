"""Newline-delimited JSON-RPC 2.0 client over the signal-cli daemon UNIX socket.

The daemon's socket mode (SocketHandler -> SignalJsonRpcDispatcherHandler) is the only
transport that delivers server-initiated ``callEvent`` notifications; the HTTP API is
request/response only. Wire format: one JSON object per line, in both directions.

Requests:  {"jsonrpc":"2.0","id":<int>,"method":"<m>","params":{...}}
Responses: {"jsonrpc":"2.0","id":<int>,"result":{...}} | {"error":{...}}
Notes:     {"jsonrpc":"2.0","method":"callEvent","params":{"subscription":<id>,"result":{callId,state,number,uuid,isOutgoing,...}}}
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any, Callable, Optional

logger = logging.getLogger("signal-voice.rpc")


class RpcError(Exception):
    def __init__(self, code: Any, message: str, data: Any = None):
        super().__init__(f"Local RPC error {code}")
        self.code = code
        self.data = data


class SignalRpcStream:
    """One dedicated account per socket, with a synchronous event callback.

    The callback receives the complete event including its method. After a
    disconnect the owner must reconnect, subscribe and verify active calls.
    """

    def __init__(self, socket_path: str, account: str,
                 on_notification: Callable[[dict], None],
                 on_disconnect: Optional[Callable[[], None]] = None):
        self.socket_path = socket_path
        self.account = account
        self._on_notification = on_notification
        self._on_disconnect = on_disconnect
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self._next_id = 1
        self._pending: dict[int, asyncio.Future] = {}
        self._read_task: Optional[asyncio.Task] = None
        self._running = False
        self._write_lock = asyncio.Lock()

    @property
    def connected(self) -> bool:
        return self._writer is not None and not self._writer.is_closing()

    async def connect(self) -> None:
        if self._running:
            raise RuntimeError("Already connected")
        await self._connect_once()
        self._running = True
        self._read_task = asyncio.create_task(self._read_loop())

    async def _connect_once(self) -> None:
        self._reader, self._writer = await asyncio.open_unix_connection(self.socket_path)
        logger.info('connected to signal-cli socket')

    async def _read_loop(self) -> None:
        assert self._reader is not None
        buffer = b""
        while self._running:
            try:
                chunk = await self._reader.read(65536)
            except (asyncio.IncompleteReadError, ConnectionError, OSError):
                chunk = b""
            if not chunk:
                break
            buffer += chunk
            if len(buffer) > 2_097_152:
                break
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    logger.warning('Voice adapter event')
                    continue
                if isinstance(msg, dict):
                    self._dispatch(msg)
        # Connection lost.
        if self._running:
            self._running = False
            if self._writer:
                self._writer.close()
            logger.warning("Local Signal connection closed")
            if self._on_disconnect:
                try:
                    self._on_disconnect()
                except Exception:
                    logger.error('Voice adapter event')
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(ConnectionError("signal-cli socket disconnected"))
            self._pending.clear()

    def _dispatch(self, msg: dict) -> None:
        if "id" in msg and ("result" in msg or "error" in msg):
            fut = self._pending.pop(msg["id"], None)
            if fut is None or fut.done():
                return
            if "error" in msg:
                err = msg["error"] or {}
                fut.set_exception(RpcError(err.get("code"), err.get("message", ""), err.get("data")))
            else:
                fut.set_result(msg.get("result"))
        elif "method" in msg:
            try:
                self._on_notification(msg)
            except Exception:
                logger.error('Voice adapter event')

    async def call(self, method: str, params: Optional[dict] = None,
                   timeout: float = 30.0) -> Any:
        if not self.connected:
            raise ConnectionError("signal-cli socket not connected")
        req_id = self._next_id
        self._next_id += 1
        payload = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            payload["params"] = params
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        data = (json.dumps(payload) + "\n").encode()
        self._pending[req_id] = fut
        try:
            async with self._write_lock:
                self._writer.write(data)
                await self._writer.drain()
            return await asyncio.wait_for(fut, timeout=timeout)
        finally:
            self._pending.pop(req_id, None)

    async def close(self) -> None:
        self._running = False
        for pending in self._pending.values():
            if not pending.done():
                pending.cancel()
        self._pending.clear()
        if self._writer:
            try:
                self._writer.close()
                await self._writer.wait_closed()
            except Exception:
                pass
        if self._read_task:
            self._read_task.cancel()


def default_socket_path() -> str:
    """signal-cli daemon default UNIX socket: $XDG_RUNTIME_DIR/signal-cli/socket."""
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return os.path.join(runtime, "signal-cli", "socket")
