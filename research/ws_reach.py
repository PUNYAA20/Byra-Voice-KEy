"""Free reachability probe of the DetectifAI live stream WebSocket (no key, bad token -> expect 4401)."""
import asyncio, json, sys, time
import websockets

async def main():
    url = "wss://platform.detectif.ai/v1/stream?checks=deepfake,verify&speaker_id=x&encoding=mulaw&sample_rate=8000&token=stk_invalid"
    t0 = time.time()
    try:
        async with websockets.connect(url, origin="http://localhost:5000", open_timeout=20) as ws:
            print("connected in %.2fs" % (time.time() - t0))
            try:
                while True:
                    print("msg:", (await asyncio.wait_for(ws.recv(), 10))[:300])
            except websockets.ConnectionClosed as e:
                print("closed:", e.rcvd.code if e.rcvd else None, e.rcvd.reason if e.rcvd else "")
    except Exception as e:
        print("connect error after %.2fs:" % (time.time() - t0), repr(e)[:300])

asyncio.run(main())
