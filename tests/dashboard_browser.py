"""Browser interaction smoke test. Run with the same Chrome path as map_browser.py."""
import asyncio
import json
import sys
import threading
from time import perf_counter
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from werkzeug.serving import make_server
from map_browser import check
import app


async def exercise(ws, origin):
    serial = 0
    errors = []
    async def cmd(method, **params):
        nonlocal serial
        serial += 1
        await ws.send(json.dumps(dict(id=serial,method=method,params=params)))
        async with asyncio.timeout(15):
            async for raw in ws:
                message=json.loads(raw)
                if message.get("method")=="Runtime.exceptionThrown":
                    errors.append(message["params"]["exceptionDetails"])
                if message.get("id")==serial:
                    assert "error" not in message,message
                    return message["result"]

    async def js(code):
        r=await cmd("Runtime.evaluate",expression=code,returnByValue=True,awaitPromise=True)
        assert "exceptionDetails" not in r,r
        return r["result"].get("value")

    async def wait(code):
        async with asyncio.timeout(15):
            while not await js(code):
                await asyncio.sleep(.05)

    async def open_view(view):
        await cmd("Page.navigate",url=origin+"/?view="+view)
        await wait(f'document.readyState==="complete" && document.body?.dataset.view==="{view}"')
        assert await js('document.querySelector("main h1").textContent.length>0')

    await cmd("Runtime.enable")
    await cmd("Emulation.setDeviceMetricsOverride",width=1440,height=900,deviceScaleFactor=1,mobile=False)
    await open_view("analysis")
    start=perf_counter()
    await js('document.querySelector(".primary").click()')
    await wait('document.querySelectorAll(".sampleResult").length===4')
    elapsed=perf_counter()-start
    assert await js('document.querySelectorAll(".sampleResult meter").length===24 && !document.querySelector("#report").hidden')
    await js('document.querySelector("#engine").value="transition";document.querySelector(".primary").click()')
    await wait('document.querySelectorAll(".sampleResult small").length===4')
    await cmd("Page.navigate",url=origin+"/?view=overview")
    await wait('document.readyState==="complete" && performance.getEntriesByType("navigation")[0].duration>0 && document.querySelectorAll(".recent-grid article").length===3')
    print("Overview document load",await js('Math.round(performance.getEntriesByType("navigation")[0].duration)'),"ms",flush=True)
    await js('document.querySelector(".recent-grid a[href*=analysis][href*=Akvan]").click()')
    await wait('document.readyState==="complete" && document.querySelector("#analysis")?.onsubmit && document.querySelector("#collection")?.value==="Akvan" && document.querySelectorAll(".sample:checked").length===4')
    recent_start=perf_counter()
    await js('document.querySelector(".primary").click()')
    await wait('document.querySelectorAll(".sampleResult").length===4')
    print(f"Akvan four-image click-to-results {perf_counter()-recent_start:.3f}s.",flush=True)
    await open_view("broadcaster")
    await js('document.querySelector("#language").value="hi-IN";document.querySelector("#language").onchange()')
    assert await js('document.querySelector("#script").textContent.includes("भारतीय")')
    await open_view("comparison")
    assert await js('document.querySelectorAll("svg polyline").length===4')
    await js('document.querySelector("#compare-hour").value=document.querySelector("#compare-hour").max;document.querySelector("#compare-hour").oninput()')
    assert await js('document.querySelectorAll("#scan-comparison img").length===3')
    await open_view("transitions")
    await js('document.querySelector("#sim").value=120;document.querySelector("#sim").oninput()')
    assert await js('document.querySelector("#simvalue").textContent.includes("Super cyclonic storm")')
    await open_view("time")
    await js('document.querySelector("#jump").selectedIndex=2;document.querySelector("#jump").onchange()')
    assert await js('document.querySelector("#map").src.includes("time=")')
    await open_view("research")
    await js('document.querySelector("details summary").click()')
    assert await js('document.querySelectorAll("table").length>=4 && document.querySelector("details").open')
    await js('document.querySelector("#matrix button:not(:disabled)").click()')
    await js('document.querySelector("#mistakes img").scrollIntoView()')
    await wait('document.querySelector("#mistakes img")?.naturalWidth>0')
    await js('document.querySelector("#cohort").value="external";document.querySelector("#cohort").onchange()')
    assert await js('document.querySelector("#study-storm").options.length===3')
    await open_view("forecast")
    await js('document.querySelector("#horizon").value="24";document.querySelector("#horizon").onchange()')
    assert await js('document.querySelectorAll("#forecast-rows tbody tr").length>0')
    await open_view("dataset")
    await js('document.querySelector("#matched").click()')
    assert await js('document.querySelectorAll("#records tbody tr").length===document.querySelectorAll("#records a[href^=\'/frame/\']").length')
    await open_view("presentation")
    assert await js('Boolean(document.querySelector("a[download]"))')
    await cmd("Emulation.setDeviceMetricsOverride",width=390,height=844,deviceScaleFactor=2,mobile=True)
    for view in app.VIEWS:
        await open_view(view)
        assert await js("document.documentElement.scrollWidth<=390"),view
    await js('document.querySelector("#menu").click()')
    assert await js('document.querySelector("#menu").getAttribute("aria-expanded")==="true"')
    with TemporaryDirectory() as folder:
        path=Path(folder)/"presentation.html"
        with urlopen(origin+"/presentation/download") as reply:
            path.write_bytes(reply.read())
        await cmd("Network.enable")
        await cmd("Network.emulateNetworkConditions",offline=True,latency=0,
                  downloadThroughput=0,uploadThroughput=0)
        await cmd("Page.navigate",url=path.as_uri())
        await wait('document.readyState==="complete" && document.querySelector("#slide")?.options.length===5 && document.querySelectorAll("article").length===4')
        await js('document.querySelector("#slide").selectedIndex=4;document.querySelector("#slide").dispatchEvent(new Event("change"))')
        assert await js('document.querySelectorAll("article")[3].hidden===false && document.querySelectorAll("article img")[3].naturalWidth>0')
    assert not errors,errors
    print(f"PASS desktop workflows and all mobile layouts. Warm four-image click-to-results {elapsed:.3f}s.")


if __name__=="__main__":
    server=make_server("127.0.0.1",0,app.app,threaded=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        asyncio.run(check(sys.argv[1],run=lambda ws,_:exercise(ws,f"http://127.0.0.1:{server.server_port}")))
    finally:
        server.shutdown()
