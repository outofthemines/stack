import asyncio
import importlib.util
import json
import unittest
from unittest.mock import patch
from collections import Counter
from bench import cases
from bench.run import workload, fixture
from bridge.router import Bridge, Event, incoming_call, direct_message
from bridge.endpoint import Endpoint, spoken_reply
from bridge.session import handle_event, play_response
from bridge.signal_rpc import SignalRpcStream
from bridge.stt_engine import SttEngine
import engine
import local_model

RING = {"method": "callEvent", "params": {"result": {
    "state": "RINGING_INCOMING", "isOutgoing": False, "uuid": "sample", "callId": 1}}}
DM = {"method": "receive", "params": {"envelope": {
    "sourceUuid": "sample", "dataMessage": {"message": "2+2"}}}}


class Stack(unittest.TestCase):
    def test_plan(self):
        rows = list(workload())
        self.assertEqual(Counter(g for g, _, _ in rows), dict(primary=44, followup=8, history=4, burst=3))
        for group, c, req in rows:
            self.assertTrue(cases.judge(c, *fixture(c)), c["name"])
            self.assertFalse(cases.judge(c, "null", [], "stop"))
            self.assertNotIn("expected", req)

    def test_bad_formula(self):
        with self.assertRaises(ValueError):
            cases.formula("int(1)")
        self.assertFalse(cases.judge(cases.suite()[2], '{"expr":"1","expr":"0"}', [], "stop"))

    def test_calls_never_executed(self):
        c = next(c for c in cases.suite() if c.get("tools"))
        _, calls, why = fixture(c)
        self.assertFalse(cases.judge(c, "", calls + calls, why))
        calls[0]["name"] = "unknown"
        self.assertFalse(cases.judge(c, "", calls, why))

    def test_profiles(self):
        args = engine.launch("chat", "demo", reference=True)
        self.assertEqual(int(args[args.index("-c")+1]), 3*196608)
        for key in ("fp8","nvfp4"):
            args = engine.launch(key, "main", "draft")
            self.assertIn("127.0.0.1", args)
            self.assertEqual(args[args.index("--max-num-seqs")+1], "1")
            self.assertEqual(json.loads(args[args.index("--speculative-config")+1])["num_speculative_tokens"], 7)

    def test_routing(self):
        with patch("local_model.completion", return_value={"finish_reason":"stop",
                                                   "message":{"content":"42"}}) as fake:
            for heavy in (False, True):
                self.assertEqual(local_model.ask("question", heavy=heavy), "42")
                port, request = fake.call_args.args
                self.assertEqual(port, 8082 if heavy else 8081)
                self.assertEqual(request["model"], "reason" if heavy else "chat")
                self.assertNotIn("tools", request)

    def test_guard(self):
        bridge = Bridge(["ok"], ask=None, transcribe=None, synthesize=None)
        for ev in [Event("", "dm"), Event("no", "call"), Event("ok", "dm", group=True),
                   Event("ok", "dm", outgoing=True), Event("ok", "send")]:
            self.assertRaises(PermissionError, bridge.authorize, ev)
        self.assertIsNone(direct_message({"method":"receive","params":{"envelope":{
            "sourceUuid":"sample","dataMessage":{"groupInfo":{}, "message":"hi"}}}}))
        self.assertIsNone(incoming_call({"method":"callEvent","params":{"result":{
            **RING["params"]["result"], "isOutgoing":True}}}))

    def test_notification_boundary(self):
        seen = []
        rpc = SignalRpcStream("unused", "unused", seen.append)
        rpc._dispatch(RING)
        self.assertEqual(incoming_call(seen[0])[1], 1)

    def test_dispatch(self):
        actions = []
        async def accept(peer, call):
            actions.append((peer,call))
        async def reply(peer, text):
            actions.append((peer,text))
        async def run():
            for allowed in (set(), {"sample"}):
                for event in (RING, DM):
                    ok = await handle_event(event, allowed=allowed, accept=accept,
                                            reply=reply, conversation=lambda q: "4")
                    self.assertEqual(ok, bool(allowed))
        asyncio.run(run())
        self.assertEqual(actions, [("sample",1),("sample","4")])

    def test_pcm(self):
        q = bytes(1280)
        tone = b"\x00\x10\x00\xf0" * 320
        ep = Endpoint({})
        for frame in [q]*7 + [tone]*4 + [q]*22:
            self.assertIsNone(ep.feed(frame)[1])
        self.assertTrue(ep.feed(q)[1])
        ep = Endpoint({})
        self.assertFalse(any(ep.feed(frame)[1] for frame in [tone]*3 + [q]*24))
        self.assertEqual(spoken_reply("4"), "It's four.")
        self.assertEqual(SttEngine().beam_size, 3)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "Optional audio dependency")
    def test_pacing(self):
        class Pipe:
            connected = True
            def __init__(self):
                self._sock = self
                self.blocks = []
            def sendall(self, buf):
                self.blocks.append(len(buf))
        pipe = Pipe()
        asyncio.run(play_response(pipe, "4", asyncio.Event(), lambda _: [bytes(960)]))
        self.assertEqual(pipe.blocks, [960, 960])


if __name__ == "__main__":
    unittest.main()
