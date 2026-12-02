"""Offline browser regression for the map. Usage: python tests/map_browser.py PATH_TO_CHROME

Requires websockets >= 15 and the Flask project dependencies.
"""
import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen

from websockets.asyncio.client import connect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import build_explorer_html


async def check(browser, run=None):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        folder = Path(directory)
        page = folder / "explorer.html"
        page.write_text(build_explorer_html(offline=True), encoding="utf8")
        profile = folder / "profile"
        process = subprocess.Popen([
            browser, "--headless=new", "--disable-gpu", "--disable-extensions",
            "--no-first-run", "--remote-debugging-port=0", f"--user-data-dir={profile}", "about:blank",
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            port_file = profile / "DevToolsActivePort"
            async with asyncio.timeout(15):
                while not port_file.exists():
                    await asyncio.sleep(.1)
            port = port_file.read_text().splitlines()[0]
            with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as reply:
                tab = next(t for t in json.load(reply) if t["type"] == "page")
            async with connect(tab["webSocketDebuggerUrl"], proxy=None) as ws:
                await (run or exercise)(ws, page.as_uri())
        finally:
            process.terminate()
            process.wait(timeout=10)


async def exercise(ws, page):
    errors = []
    sequence = 0

    async def invoke(method, **params):
        nonlocal sequence
        sequence += 1
        await ws.send(json.dumps(dict(id=sequence, method=method, params=params)))
        async with asyncio.timeout(8):
            async for message in ws:
                response = json.loads(message)
                if response.get("method") == "Runtime.exceptionThrown":
                    errors.append(response["params"])
                if response.get("id") == sequence:
                    assert "error" not in response, response
                    return response["result"]

    async def js(expression):
        reply = await invoke("Runtime.evaluate", expression=expression, returnByValue=True)
        assert "exceptionDetails" not in reply, reply
        return reply["result"].get("value")

    async def open_at(width, height, query, ready):
        await invoke("Emulation.setDeviceMetricsOverride", width=width, height=height,
                     deviceScaleFactor=2 if width < 500 else 1, mobile=width < 500)
        await invoke("Page.navigate", url=page + query)
        for _ in range(150):
            if await js(ready):
                return
            await asyncio.sleep(.05)
        raise AssertionError((ready, errors, await js('document.title+" "+location.href+" "+document.body.innerText.slice(0,300)')))

    await invoke("Runtime.enable")
    await open_at(1366, 768, "?storm=Amphan&time=2020-05-18T03%3A00%3A00Z",
                  'document.querySelector("#frame")?.naturalWidth > 0')
    assert await js('viewRows[index].time === "2020-05-18T03:00:00Z"')
    assert await js('!$("frame").hidden && $("legend").children.length === 7')
    await js('$("speed").value="4"; $("play").click()')
    await asyncio.sleep(.5)
    assert await js('$("play").textContent === "Pause" && viewRows[index].time > "2020-05-18T03:00:00Z"')
    await js('$("play").click(); $("plus").click()')
    assert await js('timer===null && zoom>1')
    await js('$("home").click(); $("layer").value="coast"; $("layer").dispatchEvent(new Event("change"))')
    assert await js('zoom===1')
    for name, text in [("91W", "Aceh"), ("90S", "Bengkulu")]:
        await js(f'$("system").value="{name}"; $("system").dispatchEvent(new Event("change"))')
        assert await js(f'$("timeline").hidden && $("location").textContent.includes("{text}")')

    await open_at(375, 667, "?storm=Fani&compact=1", 'document.querySelector("#system")?.value==="Fani"')
    assert await js('document.documentElement.scrollWidth===375 && $("controls").hidden')
    await js('$("drawer-toggle").click()')
    assert await js('!$("controls").hidden && $("drawer").getBoundingClientRect().bottom <= $("timeline").getBoundingClientRect().top')
    assert await js('terrain.naturalWidth>0 && $("map").width===750')
    assert not errors, errors
    print("PASS: offline map at 1366x768 and 375x667; synchronized image, deep link, stages, playback, zoom/reset, references and layout.")


if __name__ == "__main__":
    asyncio.run(check(sys.argv[1]))


