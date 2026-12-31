"""No accounts or hardware needed. The model probe is opt-in and loopback only."""
import argparse
from bridge.router import Bridge, Event, direct_message, incoming_call
from local_model import ask


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--probe", choices=("chat", "reason"))
    p.add_argument("--model", help="Override the local model alias")
    p.add_argument("--port", type=int)
    opts = p.parse_args()
    if opts.probe:
        reply = ask("Compute 21 plus 21. Return just the digits.", heavy=opts.probe == "reason",
                    port=opts.port, model=opts.model)
        if reply != "42":
            raise SystemExit("Expected 42. Check the local model alias, template and output limit.")
        print("Local model replied 42")
        return
    bridge = Bridge(["fixture"], ask=lambda question: "4" if question == "2+2" else "unknown",
                    transcribe=lambda pcm: "2+2", synthesize=lambda phrase: [phrase])
    event = direct_message({"method": "receive", "params": {"envelope": {
        "sourceUuid": "fixture", "dataMessage": {"message": "2+2"}}}})
    print("DM reply =", bridge.message(event))
    event, _ = incoming_call({"method": "callEvent", "params": {"result": {
        "uuid": "fixture", "callId": 7, "isOutgoing": False, "state": "RINGING_INCOMING"}}})
    quiet = bytes(1280)
    tone = b"\x00\x10\x00\xf0" * 320
    chunks = list(bridge.call(event, [quiet]*7 + [tone]*8 + [quiet]*23))
    if chunks != ["It's four."]:
        raise RuntimeError("Synthetic recognition path failed")
    print("Call reply =", chunks[0])
    try:
        bridge.message(Event("unknown", "dm", "2+2"))
    except PermissionError:
        print("Unknown sender rejected")
    else:
        raise RuntimeError("Expected a denial")


if __name__ == "__main__":
    main()
