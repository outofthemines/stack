"""Inbound adapters. Host code supplies authenticated events, ASR and delivery."""
from dataclasses import dataclass
from .endpoint import Endpoint, spoken_reply


@dataclass(frozen=True)
class Event:
    # peer comes from the daemon envelope. Never populate it from message text.
    peer: str
    kind: str
    text: str = ""
    outgoing: bool = False
    group: bool = False


class Bridge:
    def __init__(self, allowed=(), *, ask, transcribe, synthesize):
        self.allowed = frozenset(x for x in allowed if isinstance(x, str) and x.strip())
        self.ask = ask
        self.transcribe = transcribe
        self.synthesize = synthesize

    def authorize(self, event):
        if (not event.peer or event.peer not in self.allowed or event.outgoing
                or event.group or event.kind not in ("dm", "call")):
            raise PermissionError("Inbound event rejected")

    def message(self, event):
        self.authorize(event)
        if event.kind != "dm" or not event.text.strip():
            raise ValueError("Expected a direct text message")
        return self.ask(event.text)

    def call(self, event, frames):
        self.authorize(event)
        if event.kind != "call":
            raise ValueError("Expected incoming call")
        endpoint = Endpoint({})
        for frame in frames:
            if len(frame) != 1280:
                raise ValueError("Expected a 40 ms mono 16 kHz signed PCM16 frame")
            _, clip = endpoint.feed(frame)
            if clip is None:
                continue
            question = self.transcribe(clip)
            if question and question.strip():
                answer = self.ask(question)
                yield from self.synthesize(spoken_reply(answer))


def direct_message(notification):
    """Normalize signal-cli JSON-RPC notifications. Drop receipts, sync and groups."""
    if not isinstance(notification, dict) or notification.get("method") != "receive":
        return None
    params = notification.get("params") or {}
    if not isinstance(params, dict):
        return None
    data = params.get("result", params)
    if not isinstance(data, dict):
        return None
    envelope = data.get("envelope") or {}
    if not isinstance(envelope, dict):
        return None
    message = envelope.get("dataMessage") or {}
    if (not isinstance(message, dict) or envelope.get("isOutgoing") or message.get("isOutgoing")
            or "groupInfo" in message or "groupV2" in message or "syncMessage" in envelope
            or message.get("attachments") or message.get("reaction")):
        return None
    peer, text = envelope.get("sourceUuid"), message.get("message")
    if isinstance(peer, str) and peer and isinstance(text, str) and text.strip():
        return Event(peer, "dm", text)
    return None


def incoming_call(notification):
    """Return the peer and transient ID only for an explicitly inbound ringing event."""
    if not isinstance(notification, dict) or notification.get("method") != "callEvent":
        return None
    params = notification.get("params")
    if not isinstance(params, dict) or not isinstance(params.get("result"), dict):
        return None
    result = params["result"]
    if (result.get("state") != "RINGING_INCOMING" or result.get("isOutgoing") is not False
            or type(result.get("callId")) is not int or not isinstance(result.get("uuid"), str)
            or not result["uuid"]):
        return None
    return Event(result["uuid"], "call"), result["callId"]
