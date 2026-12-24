#!/usr/bin/env python3
"""Check Streamlit Community Cloud apps using a real browser session.

A plain HTTP GET can return only the static shell and may not boot a sleeping
Community Cloud app. Playwright executes the frontend, establishes its
WebSocket session, and checks the app's rendered heading.
"""
from __future__ import annotations

import re
import sys
import time
from dataclasses import dataclass

from playwright.sync_api import (
    Browser,
    Page,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)


@dataclass(frozen=True)
class App:
    name: str
    url: str
    expected_heading: str


APPS = (
    App(
        "Possibility Explorer",
        "https://possibility-explorer.streamlit.app/",
        "Possibility Explorer",
    ),
    App(
        "LLM Provider Resilience Lab",
        "https://llm-provider-resilience-lab.streamlit.app/",
        "LLM Provider Resilience Lab",
    ),
    App(
        "Research Intelligence Lab",
        "https://research-intelligence-lab.streamlit.app/",
        "Research Intelligence",
    ),
    App(
        "Agentic AI Simulator",
        "https://agentic-ai-simulator.streamlit.app/",
        "Agentic AI Control Centre",
    ),
)

NAVIGATION_TIMEOUT_MS = 90_000
APP_READY_TIMEOUT_MS = 120_000
MAX_ATTEMPTS = 2


def wait_for_app(page: Page, app: App) -> None:
    heading = page.get_by_role(
        "heading",
        name=re.compile(re.escape(app.expected_heading), re.IGNORECASE),
    )
    heading.wait_for(state="visible", timeout=APP_READY_TIMEOUT_MS)


def visit_app(browser: Browser, app: App) -> None:
    last_error: Exception | None = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        context = browser.new_context(
            viewport={"width": 1440, "height": 1000},
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()
        try:
            response = page.goto(
                app.url,
                wait_until="domcontentloaded",
                timeout=NAVIGATION_TIMEOUT_MS,
            )
            if response is not None and response.status >= 500:
                raise RuntimeError(
                    f"initial page returned HTTP {response.status}"
                )

            wake_button = page.get_by_role(
                "button",
                name=re.compile(r"get this app back up", re.IGNORECASE),
            )
            if wake_button.count() > 0 and wake_button.first.is_visible():
                print(f"{app.name}: waking sleeping Community Cloud app")
                wake_button.first.click(timeout=15_000)

            wait_for_app(page, app)
            print(
                f"{app.name}: healthy "
                f"(rendered heading verified; final URL {page.url})"
            )
            return
        except (PlaywrightTimeoutError, RuntimeError) as exc:
            last_error = exc
            print(
                f"{app.name}: attempt {attempt}/{MAX_ATTEMPTS} did not become ready "
                f"({type(exc).__name__}: {exc})",
                file=sys.stderr,
            )
            if attempt < MAX_ATTEMPTS:
                time.sleep(5)
        finally:
            context.close()

    raise RuntimeError(
        f"{app.name} failed browser readiness after {MAX_ATTEMPTS} attempts: "
        f"{last_error}"
    )


def main() -> int:
    failures: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for app in APPS:
                try:
                    visit_app(browser, app)
                except Exception as exc:  # report every failed app in one run
                    failures.append(f"{app.name}: {exc}")
        finally:
            browser.close()

    if failures:
        print("Streamlit runtime checks failed:", file=sys.stderr)
        for failure in failures:
            print(f"- {failure}", file=sys.stderr)
        return 1

    print(f"All {len(APPS)} Streamlit apps rendered successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
