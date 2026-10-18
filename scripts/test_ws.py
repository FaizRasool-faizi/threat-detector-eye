import asyncio
import websockets
import json

async def test_ws():
    uri = "ws://127.0.0.1:8001/api/v1/ws/telemetry"
    print(f"Connecting to {uri}...")
    try:
        async with websockets.connect(uri) as ws:
            print("[+] WebSocket Connected successfully!")
            msg = await asyncio.wait_for(ws.recv(), timeout=3.0)
            print(f"[+] Received message: {msg[:100]}...")
    except Exception as e:
        print(f"[!] Error: {e}")

asyncio.run(test_ws())
