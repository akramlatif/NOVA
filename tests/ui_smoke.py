"""Run after npm build. Only the loopback test server and fixture data are used."""
from functools import partial
from io import BytesIO
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def mock_api(route):
    path = route.request.url.split("/api/")[-1].split("?")[0]
    data = {
        "system/status": dict(cpu_percent=18, ram_percent=42, ram_used_gb=3.4,
                              ram_total_gb=8, disk_percent=20, disk_free_gb=30, active_tasks=2, running_agents=["task_orchestrator"]),
        "settings": dict(memory_enabled=True, model_name="Local model"),
        "voice/status": dict(wakeword_enabled=False, speech_rate=175),
        "devices/pair/request": dict(code="NOVA-1234ABCD", expires_in_seconds=300),
        "auth/register": dict(username="demo", access_token="fixture"),
        "auth/login": dict(username="demo", access_token="fixture"),
        "conversations": [dict(id="test", title="Demo chat")] if route.request.headers.get("x-demo-chat") else [],
        "chat": dict(message="Test reply", conversation_id="test"),
        "conversations/test": dict(messages=[dict(role="assistant", content="Test reply")]),
    }
    route.fulfill(json=data.get(path, []))


def capture_preview(page, output):
    """Encode actual Edge frames. Only --animate needs Pillow."""
    from PIL import Image

    frames = []
    for index in range(36):
        if index == 18:
            page.get_by_role("button", name="Plan my day").click()
            page.mouse.move(0, 0)
        page.evaluate("""time => document.querySelector('.nova-orb').getAnimations({subtree:true})
            .forEach(animation => { animation.pause(); animation.currentTime = time; })""", index * 360)
        frame = Image.open(BytesIO(page.screenshot())).convert("RGB")
        if not frames:
            palette = frame.quantize(colors=255)
        frames.append(frame.quantize(palette=palette, dither=Image.Dither.NONE))
    frames[0].save(output / "nova-welcome.gif", save_all=True, append_images=frames[1:],
                   duration=100, loop=0, optimize=False)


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
            page.get_by_text("Local service connected").wait_for(state="attached")
            assert page.locator("aside progress").evaluate_all("bars => bars.map(bar => bar.value)") == [18, 42]
            panel = page.get_by_label("System overview")
            assert panel.is_visible() == (width == 1280)
            assert page.locator(".service").inner_text().lower() == "online"
            if width == 1280:
                assert panel.locator(".dial strong").inner_text() == "20%"
                assert panel.get_by_text("task orchestrator").is_visible()
                assert panel.locator("b").all_text_contents() == ["2", "1", "0"]
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.emulate_media(reduced_motion="reduce")
            assert page.locator(".rotor").first.evaluate("el => !el.getAnimations().length")
            page.screenshot(path=output / f"nova-{width}.png")
            page.emulate_media(reduced_motion="no-preference")
            if width == 1280 and "--animate" in sys.argv:
                capture_preview(page, output)
            page.get_by_role("button", name="Plan my day").click()
            composer = page.get_by_label("Message", exact=True)
            assert composer.input_value().startswith("Help me plan my day")
            assert composer.evaluate("el => el === document.activeElement")
            page.get_by_label("Mode").select_option("task")
            assert not page.locator(".suggestions").count()
            assert composer.input_value() == ""
            page.get_by_label("Mode").select_option("chat")
            page.set_extra_http_headers({"x-demo-chat": "yes"})
            page.locator("textarea").fill("Hello")
            page.get_by_label("Send", exact=True).click()
            page.get_by_text("Test reply").wait_for()
            message = page.get_by_label("Message", exact=True)
            picker = page.get_by_label("Conversation", exact=True)
            picker.select_option("test")
            message.fill("First chat draft")
            page.get_by_label("Mode").select_option("task")
            assert message.input_value() == ""
            message.fill("Different task draft")
            picker.select_option("")
            assert page.get_by_label("Mode").input_value() == "chat"
            assert message.input_value() == ""
            message.fill("New thread draft")
            picker.select_option("test")
            assert message.input_value() == "First chat draft"
            page.get_by_label("Mode").select_option("task")
            assert message.input_value() == "Different task draft"
            for name in ["Tasks", "Voice", "Memory", "Devices", "Settings", "System"]:
                page.get_by_role("navigation").get_by_text(name).click()
                page.locator("main h1").wait_for()
                if name == "Devices":
                    generate = page.get_by_role("button", name="Generate Pairing Code")
                    assert generate.is_disabled()
                    page.get_by_role("button", name="Create a local account").click()
                    password = page.get_by_label("Password", exact=True)
                    page.get_by_label("Username", exact=True).fill("demo")
                    password.fill("short")
                    assert not password.evaluate("el => el.validity.valid")
                    password.fill("fixture passphrase")
                    page.screenshot(path=output / f"devices-{width}.png")
                    with page.expect_request("**/api/auth/register"):
                        page.get_by_role("button", name="Create account", exact=True).click()
                    generate.click()
                    code = page.get_by_text("NOVA-1234ABCD", exact=True)
                    code.wait_for()
                    page.get_by_role("button", name="Logout").click()
                    assert code.count() == 0
                    assert generate.is_disabled()
                    assert password.input_value() == ""
                    password.fill("fixture passphrase")
                    with page.expect_request("**/api/auth/login"):
                        page.get_by_role("button", name="Sign in", exact=True).click()
                    page.get_by_role("button", name="Logout").wait_for()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.get_by_role("navigation").get_by_text("Chat", exact=True).click()
            assert message.input_value() == "First chat draft"
            picker.select_option("")
            assert message.input_value() == "New thread draft"
            if width == 1280:
                panel.get_by_role("button", name="System details").click()
                page.locator("main h1").wait_for()
                page.get_by_role("navigation").get_by_text("Chat", exact=True).click()
                panel.get_by_role("button", name="Review tasks").click()
                page.locator("main h1").wait_for()
                page.route("**/api/system/status", lambda route: route.fulfill(status=503, json={}))
                page.get_by_role("navigation").get_by_text("Chat", exact=True).click()
                page.get_by_text("Service unavailable").wait_for()
                assert panel.get_by_text("Storage unavailable").is_visible()
                assert not page.locator("aside progress").count()
            assert not errors, errors
            page.close()
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
