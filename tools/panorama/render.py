"""Рендерит панораму главной страницы: шесть граней куба из scene.html → static/pano/face0..5.jpg.

Нужен Microsoft Edge и интернет (three.js грузится с jsdelivr).
Запуск из корня проекта:  .venv\\Scripts\\python.exe tools/panorama/render.py
"""
import asyncio
import base64
import io
import json
import subprocess
import tempfile
import urllib.request
from pathlib import Path

import websockets
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
SCENE = Path(__file__).with_name("scene.html").as_uri()
OUT = ROOT / "static" / "pano"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 9371
FACE = 1280  # пикселей на грань; мобильным GPU хватает с запасом


async def main():
    proc = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={PORT}",
                             f"--user-data-dir={tempfile.mkdtemp()}", "--no-first-run", "about:blank"])
    try:
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                page = next(t for t in tabs if t["type"] == "page")
                break
            except Exception:
                await asyncio.sleep(0.3)
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=None) as ws:
            n = 0

            async def cmd(method, **params):
                nonlocal n
                n += 1
                await ws.send(json.dumps({"id": n, "method": method, "params": params}))
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get("method") == "Runtime.exceptionThrown":
                        print("JS error:", json.dumps(msg["params"])[:600])
                    if msg.get("id") == n:
                        return msg.get("result", {})

            await cmd("Runtime.enable")
            await cmd("Page.navigate", url=SCENE)
            for _ in range(240):
                await asyncio.sleep(0.5)
                r = await cmd("Runtime.evaluate", expression="window.done===true", returnByValue=True)
                if r.get("result", {}).get("value"):
                    break
            else:
                raise SystemExit("сцена не отрисовалась")
            r = await cmd("Runtime.evaluate", expression="window.faces", returnByValue=True)
            faces = r["result"]["value"]
    finally:
        proc.terminate()

    OUT.mkdir(parents=True, exist_ok=True)
    for k, url in enumerate(faces):
        img = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))).convert("RGB")
        img = img.resize((FACE, FACE), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.6))
        img.save(OUT / f"face{k}.jpg", quality=84, optimize=True, progressive=True)
        print(f"face{k}.jpg", (OUT / f"face{k}.jpg").stat().st_size // 1024, "КБ")


asyncio.run(main())
