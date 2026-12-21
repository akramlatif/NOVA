"""Run after npm build. Only the loopback test server and fixture data are used."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def mock_api(route):
    path = route.request.url.split("/api/")[-1].split("?")[0]
    data = {
        "system/status": dict(cpu_percent=18, ram_percent=42, ram_used_gb=3.4,
                              ram_total_gb=8, disk_percent=20, disk_free_gb=30, running_agents=[]),
        "settings": dict(memory_enabled=True, model_name="Local model"),
        "voice/status": dict(wakeword_enabled=False, speech_rate=175),
        "chat": dict(message="Test reply", conversation_id="test"),
        "conversations/test": dict(messages=[dict(role="assistant", content="Test reply")]),
    }
    route.fulfill(json=data.get(path, []))


def main():
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT / "frontend/dist"))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as playwright:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = playwright.chromium.launch(channel="msedge", timeout=120000)
        output = ROOT / "docs/screenshots"
        output.mkdir(exist_ok=True)
        for width in (1280, 390):
            page = browser.new_page(viewport={"width": width, "height": 844})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.route("**/api/**", mock_api)
            page.goto(f"http://127.0.0.1:{server.server_port}")
            page.locator("textarea").wait_for()
            page.screenshot(path=output / f"nova-{width}.png")
            page.locator("textarea").fill("Hello")
            page.get_by_label("Send", exact=True).click()
            page.get_by_text("Test reply").wait_for()
            for name in ["Tasks", "Voice", "Memory", "Devices", "Settings", "System"]:
                page.get_by_role("navigation").get_by_text(name).click()
                page.locator("main h1").wait_for()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            page.close()
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
