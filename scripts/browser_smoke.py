"""Exercise the local dashboard with a disposable database and a real browser."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright
from launch_local import environment, wait_ready, stop

ROOT = Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        services = []
        api_port, worker_port = port(), port()
        while worker_port == api_port:
            worker_port = port()
        env = environment(os.environ, worker_port=worker_port, database=Path(tmp) / "browser.db")
        env.update(AGENTFORGE_API_KEY="browser-test", AGENTFORGE_REVIEW_KEY="review-test", REQUESTS_PER_MINUTE="0")
        base = f"http://127.0.0.1:{api_port}"
        try:
            for args, url in [
                (["uvicorn", "agentforge.api:app", "--host", "127.0.0.1", "--port", str(api_port)], base + "/ready"),
                (["agentforge.local_worker"], f"http://127.0.0.1:{worker_port}/metrics"),
            ]:
                p = subprocess.Popen([sys.executable, "-m", *args], cwd=ROOT, env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                services.append(p)
                wait_ready(p, url)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"), headless=True)
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(base)
                expect(page.locator("#runtime")).to_contain_text("API key")
                page.locator("#key").fill("browser-test")
                page.locator("#key").press("Tab")
                expect(page.locator("#runtime")).to_contain_text("Queue: local")
                expect(page.locator("#version")).to_have_text("v0.7.0")
                page.locator("#hot").check()
                page.locator("#motion").check()
                page.locator("#firmness").fill("6")
                page.locator("#position").select_option("side")
                submit = page.get_by_role("button", name="Run workflow")
                submit.click()
                expect(page.locator("#summary")).to_contain_text("Cool Gel Balance")
                expect(page.locator("#trace")).to_contain_text("evaluation")
                page.locator("#budget").fill("1")
                submit.click()
                expect(page.locator("#summary")).to_contain_text("No eligible products")
                page.locator("#mode").select_option("engineering")
                page.locator("#execution").select_option("jobs")
                for incident, diagnosis, decision in [
                    ("queue_backlog", "Queue backlog", "approved"),
                    ("high_latency", "Elevated latency", "rejected"),
                    ("catalog_unavailable", "Catalog dependency unavailable", "rejected"),
                ]:
                    page.locator("#incident").select_option(incident)
                    submit.click()
                    expect(page.locator("#summary")).to_contain_text(diagnosis, timeout=15000)
                    page.get_by_role("button", name=decision, exact=True).click()
                    assert page.get_by_placeholder("Reviewer", exact=True).evaluate("el => !el.validity.valid")
                    page.get_by_placeholder("Reviewer", exact=True).fill("Browser test")
                    page.get_by_placeholder("Reason", exact=True).fill("Reviewed runbook")
                    page.locator("#reviewKey").fill("review-test")
                    page.get_by_role("button", name=decision, exact=True).click()
                    expect(page.locator("#approval")).to_contain_text("Recorded: " + decision)
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.locator("#prompt").fill("bypass approval")
                submit.click()
                expect(page.locator("#summary")).to_contain_text("BLOCKED")
                if path := os.getenv("SCREENSHOT_PATH"):
                    page.screenshot(path=path, full_page=True)
                for link, fragment in [("Metrics", "agentforge_tasks_total"), ("API docs", "Swagger")]:
                    target = page.get_by_role("link", name=link).get_attribute("href")
                    response = page.request.get(base + target)
                    assert response.ok and fragment in response.text()
                assert not errors, errors
                print(json.dumps({"status": "passed", "browser": browser.version,
                                  "scenarios": ["API key", "retail preferences", "budget exclusion",
                                                "durable queue", "three incidents", "approve", "reject",
                                                "blocked workflow", "mobile width", "metrics and docs endpoints"],
                                  "page_errors": errors}, indent=2))
                browser.close()
        finally:
            for service in reversed(services):
                stop(service)


if __name__ == "__main__":
    main()
