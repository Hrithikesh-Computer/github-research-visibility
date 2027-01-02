#!/usr/bin/env python3
"""Browser smoke checks and responsive screenshots for public portfolio surfaces.

Streamlit applications are checked in Chromium so their frontend and WebSocket
session are initialized. Access-gated apps are reported separately from verified
application UIs; a login heading alone never counts as a healthy application.
"""
from __future__ import annotations

import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import (
    Browser,
    Page,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)

from ui_health import count_passed_interactions



@dataclass(frozen=True)
class App:
    name: str
    url: str
    expected_heading: str
    legacy_heading: str | None = None


APPS = (
    App(
        "Portfolio website",
        "https://my-portfolio-a9ec7.web.app/",
        "Reliable AI systems, beyond the model.",
    ),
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
        "Research Intelligence Workspace",
        "https://research-intelligence-lab.streamlit.app/",
        # The deployed app's visible h1 is "Research Intelligence"; "Workspace"
        # is the internal project label, not the rendered page heading.
        "Research Intelligence",
    ),
    App(
        "Agentic AI Authority Simulator",
        "https://agentic-ai-simulator.streamlit.app/",
        "Agentic AI",
    ),
)

NAVIGATION_TIMEOUT_MS = 30_000
APP_READY_TIMEOUT_MS = 90_000
MAX_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 5
IDENTITY_PROVIDER_HOSTS = {"accounts.google.com", "login.microsoftonline.com"}
DESKTOP_VIEWPORT = {"width": 1440, "height": 1000}
MOBILE_VIEWPORT = {"width": 390, "height": 844}
MAX_DOCUMENT_OVERFLOW_PX = 24
ARTIFACT_DIR = Path("artifacts/ui-smoke")


def is_identity_provider_redirect(url: str) -> bool:
    """Recognize an identity-provider hand-off without calling it a health pass."""
    return (urlparse(url).hostname or "").lower() in IDENTITY_PROVIDER_HOSTS


def read_page_text(page: Page) -> str:
    """Read visible text from the page and all embedded app frames."""
    texts: list[str] = []
    for frame in page.frames:
        try:
            value = frame.locator("body").inner_text(timeout=2_000).strip()
        except Exception:
            value = ""
        if value:
            texts.append(value)
    return "\n".join(texts).lower()


def has_application_login_gate(page: Page) -> bool:
    """Detect password and identity-provider gates blocking protected app UI."""
    body_text = read_page_text(page)
    password_input = any(
        frame.locator('input[type="password"]').count() > 0
        for frame in page.frames
    )
    missing_credentials = any(
        marker in body_text
        for marker in (
            "this app is locked",
            "configure app_access_password",
        )
    )
    interactive_gate = any(
        marker in body_text
        for marker in (
            "private access",
            "access password",
            "sign in to continue",
        )
    )
    return missing_credentials or (password_input and interactive_gate)


def has_streamlit_signin_prompt(page: Page) -> bool:
    """Distinguish Streamlit's explicit sign-in screen from a missing app."""
    return "please sign in to continue" in read_page_text(page)


def find_app_frame(page: Page, app: App):
    """Return the frame that renders the app heading and, where relevant, controls."""
    pattern = re.compile(re.escape(app.expected_heading), re.IGNORECASE)
    uploader_pattern = re.compile(
        r"Upload your research collection",
        re.IGNORECASE,
    )
    for frame in page.frames:
        try:
            body_text = frame.locator("body").inner_text(timeout=2_000)
        except Exception:
            body_text = ""
        heading_visible = bool(pattern.search(body_text))
        if not heading_visible:
            for candidate in (
                frame.locator("h1").filter(has_text=pattern),
                frame.get_by_role("heading", name=pattern),
                frame.get_by_text(pattern, exact=False),
            ):
                try:
                    if candidate.count() and candidate.first.is_visible():
                        heading_visible = True
                        break
                except Exception:
                    continue
        if not heading_visible:
            continue

        if app.name == "Research Intelligence Workspace":
            try:
                uploader_visible = (
                    frame.get_by_text(uploader_pattern, exact=False).count() > 0
                    and frame.get_by_text(uploader_pattern, exact=False).first.is_visible()
                )
            except Exception:
                uploader_visible = False
            try:
                file_input_present = frame.locator('input[type="file"]').count() > 0
            except Exception:
                file_input_present = False
            if not uploader_visible and not file_input_present:
                continue
        return frame
    return page.main_frame



def has_streamlit_sleep_prompt(page: Page) -> bool:
    """Detect Community Cloud's inactivity screen after a wake attempt."""
    body_text = read_page_text(page)
    return (
        "this app has gone to sleep due to inactivity" in body_text
        or "get this app back up" in body_text
    )


def click_streamlit_wake_prompt(page: Page) -> bool:
    """Click the Community Cloud wake control after its sleep screen is rendered."""
    pattern = re.compile(
        r"(?:yes,\s*)?get this app back up",
        re.IGNORECASE,
    )
    for frame in page.frames:
        candidates = (
            frame.get_by_role("button", name=pattern),
            frame.get_by_role("link", name=pattern),
            frame.get_by_text(pattern, exact=False),
            frame.locator("button, a, [role='button']").filter(has_text=pattern),
        )
        for candidate in candidates:
            try:
                candidate.first.wait_for(state="visible", timeout=2_000)
                candidate.first.click(timeout=5_000)
                return True
            except Exception:
                continue
    return False


def has_streamlit_access_error(page: Page) -> bool:
    """Detect Streamlit's anonymous 'not found or no access' screen."""
    title = page.title().lower()
    body = read_page_text(page)
    return (
        title.startswith("not found")
        or "you do not have access to this app or it does not exist" in body
    )


def has_live_feature_lock(page: Page) -> bool:
    """Identify a working app whose optional paid/live feature is locked."""
    return "groq live mode is locked" in read_page_text(page)


def wait_for_app(page: Page, app: App) -> str:
    """Wait for the app's meaningful first-screen controls, not just its title."""
    pattern = re.compile(re.escape(app.expected_heading), re.IGNORECASE)
    timeout_ms = (
        120_000
        if app.name == "Research Intelligence Workspace"
        else 180_000
        if app.name == "Agentic AI Authority Simulator"
        else APP_READY_TIMEOUT_MS
    )
    deadline = time.monotonic() + timeout_ms / 1_000
    title_seen = False
    wake_attempted = False

    while time.monotonic() < deadline:
        if has_streamlit_sleep_prompt(page):
            if not wake_attempted:
                wake_attempted = True
                clicked = click_streamlit_wake_prompt(page)
                print(
                    f"{app.name}: wake control "
                    f"{'clicked' if clicked else 'not found/clickable'}"
                )
                if clicked:
                    wake_deadline = time.monotonic() + 120
                    while (
                        time.monotonic() < wake_deadline
                        and has_streamlit_sleep_prompt(page)
                    ):
                        page.wait_for_timeout(1_000)
                    if not has_streamlit_sleep_prompt(page):
                        # Start a fresh readiness window after the cold-start
                        # wait; the pre-wake deadline may already have elapsed.
                        deadline = time.monotonic() + timeout_ms / 1_000
                        continue
            return "sleeping"

        for frame in page.frames:
            try:
                body_text = frame.locator("body").inner_text(timeout=1_500)
            except Exception:
                body_text = ""
            if pattern.search(body_text):
                # Research Intelligence can render its page shell before its
                # collection controls. Treat the app as ready only when the
                # uploader is present as well.
                if app.name == "Research Intelligence Workspace":
                    if not re.search(
                        r"Upload your research collection",
                        body_text,
                        re.IGNORECASE,
                    ):
                        continue
                if app.name == "Agentic AI Authority Simulator":
                    selector = frame.get_by_role(
                        "combobox", name="Choose an authority scenario"
                    )
                    try:
                        if not selector.count() or not selector.first.is_visible():
                            continue
                    except Exception:
                        continue
                return "heading"

            candidates = (
                frame.locator("h1").filter(has_text=pattern),
                frame.get_by_role("heading", name=pattern),
                frame.get_by_text(pattern, exact=False),
            )
            for candidate in candidates:
                try:
                    if candidate.count() and candidate.first.is_visible():
                        if app.name == "Research Intelligence Workspace":
                            uploader = frame.get_by_text(
                                re.compile(
                                    r"Upload your research collection",
                                    re.IGNORECASE,
                                ),
                                exact=False,
                            )
                            if not uploader.count() or not uploader.first.is_visible():
                                continue
                        if app.name == "Agentic AI Authority Simulator":
                            selector = frame.get_by_role(
                                "combobox", name="Choose an authority scenario"
                            )
                            if not selector.count() or not selector.first.is_visible():
                                continue
                        return "heading"
                except Exception:
                    continue

        if pattern.search(page.title()):
            title_seen = True
        page.wait_for_timeout(500)

    if title_seen:
        return "title_only"
    raise PlaywrightTimeoutError(
        f"expected app heading was not rendered: {app.expected_heading!r}"
    )

def has_legacy_app_title(page: Page, app: App) -> bool:
    """Detect a hosted app that is still serving a retired title."""
    return bool(
        app.legacy_heading
        and re.search(re.escape(app.legacy_heading), page.title(), re.IGNORECASE)
    )


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def inspect_viewport(
    page: Page,
    app: App,
    viewport: dict[str, int],
    app_frame=None,
) -> dict[str, int]:
    """Capture one viewport and inspect the app frame's visible UI and overflow."""
    page.set_viewport_size(viewport)
    page.wait_for_timeout(800)
    target_frame = app_frame or page.main_frame
    metrics = target_frame.evaluate(
        """() => {
          const visible = (element) => {
            const rect = element.getBoundingClientRect();
            const style = window.getComputedStyle(element);
            return rect.width > 0 && rect.height > 0 &&
              style.display !== "none" && style.visibility !== "hidden";
          };
          const count = (selector) =>
            [...document.querySelectorAll(selector)].filter(visible).length;
          const appRoot = document.querySelector('[data-testid="stAppViewContainer"]')
            || document.body;
          const heading = document.querySelector("h1");
          return {
            viewport_width: window.innerWidth,
            document_width: document.documentElement.scrollWidth,
            body_width: document.body.scrollWidth,
            visual_elements: {
              metrics: count('[data-testid="stMetric"]'),
              charts: count('[data-testid="stPlotlyChart"], [data-testid="stVegaLiteChart"], [data-testid="stArrowVegaLiteChart"], [data-testid="stGraphVizChart"]'),
              tables: count('[data-testid="stDataFrame"], [data-testid="stTable"]'),
              images: count("img"),
              canvases: count("canvas"),
              tabs: count('[role="tab"]'),
              buttons: count("button")
            },
            computed_style: {
              app_background: window.getComputedStyle(appRoot).backgroundColor,
              heading_font_size: heading ? window.getComputedStyle(heading).fontSize : null,
              heading_visible: heading ? visible(heading) : false
            }
          };
        }"""
    )
    overflow = max(
        0,
        int(metrics["document_width"]) - int(metrics["viewport_width"]),
        int(metrics["body_width"]) - int(metrics["viewport_width"]),
    )
    metrics["horizontal_overflow_px"] = overflow
    filename = ARTIFACT_DIR / f"{slug(app.name)}-{viewport['width']}px.png"
    page.screenshot(path=str(filename), full_page=True, animations="disabled")
    return metrics


def capture_responsive_views(
    page: Page,
    app: App,
    app_frame=None,
) -> dict[str, dict[str, int]]:
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    desktop = inspect_viewport(page, app, DESKTOP_VIEWPORT, app_frame)
    mobile = inspect_viewport(page, app, MOBILE_VIEWPORT, app_frame)
    return {"desktop": desktop, "mobile": mobile}


def capture_failure_diagnostics(
    page: Page, app: App, attempt: int, error: Exception
) -> dict[str, str]:
    """Save the failed page state so a timeout can be diagnosed from CI artifacts."""
    try:
        body_text = page.locator("body").inner_text(timeout=5_000)
    except Exception:
        body_text = ""
    compact_text = re.sub(r"\s+", " ", body_text).strip()[:1_200]
    screenshot_path = ARTIFACT_DIR / (
        f"{slug(app.name)}-attempt-{attempt}-failure.png"
    )
    screenshot = ""
    try:
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        page.screenshot(
            path=str(screenshot_path),
            full_page=True,
            animations="disabled",
            timeout=10_000,
        )
        screenshot = str(screenshot_path)
    except Exception:
        pass
    return {
        "error": f"{type(error).__name__}: {error}",
        "page_title": page.title(),
        "page_text": compact_text,
        "screenshot": screenshot,
    }


def visit_app(browser: Browser, app: App) -> dict[str, object]:
    """Return a structured result; raise only for actual runtime/UI failures."""
    last_error: Exception | None = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        context = browser.new_context(
            viewport=DESKTOP_VIEWPORT,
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
                raise RuntimeError(f"initial page returned HTTP {response.status}")

            if is_identity_provider_redirect(page.url):
                return {
                    "name": app.name,
                    "url": app.url,
                    "status": "authentication_required",
                    "reason": (
                        "identity provider redirect; application UI not verified "
                        "without an authenticated synthetic account"
                    ),
                }

            wake_pattern = re.compile(
                r"(?:yes,\s*)?get this app back up",
                re.IGNORECASE,
            )
            wake_clicked = False
            # Community Cloud's wake control has appeared as both a button and
            # a link/text control. Search the top-level page and every frame.
            for frame in page.frames:
                candidates = (
                    frame.get_by_role("button", name=wake_pattern),
                    frame.get_by_role("link", name=wake_pattern),
                    frame.get_by_text(wake_pattern, exact=False),
                    frame.locator("button, a, [role='button']").filter(has_text=wake_pattern),
                )
                for candidate in candidates:
                    try:
                        if candidate.count() and candidate.first.is_visible():
                            print(
                                f"{app.name}: waking sleeping Community Cloud app"
                            )
                            candidate.first.click(timeout=15_000)
                            page.wait_for_timeout(2_000)
                            wake_clicked = True
                            break
                    except Exception:
                        continue
                if wake_clicked:
                    break

            if has_streamlit_sleep_prompt(page):
                # The sleep prompt can render after DOMContentLoaded. Retry the
                # wake control only after the prompt is visible, not just once
                # during initial navigation.
                if not wake_clicked:
                    wake_clicked = click_streamlit_wake_prompt(page)
                    print(
                        f"{app.name}: wake control "
                        f"{'clicked' if wake_clicked else 'not found/clickable'}"
                    )
                # Community Cloud can leave an app asleep even after its wake
                # prompt is clicked (for example, if the hosted app is paused
                # or its owner quota is exhausted). Record that accurately as
                # reachable-but-sleeping instead of treating the backup job as
                # a broken workflow.
                # Community Cloud cold starts can exceed a short retry window.
                # Keep the job bounded, but allow two minutes after an explicit wake.
                wake_deadline = time.monotonic() + (120 if wake_clicked else 2)
                while time.monotonic() < wake_deadline and has_streamlit_sleep_prompt(page):
                    page.wait_for_timeout(1_000)
                if has_streamlit_sleep_prompt(page):
                    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
                    screenshot: Path | None = ARTIFACT_DIR / f"{slug(app.name)}-sleeping.png"
                    try:
                        page.screenshot(path=str(screenshot), full_page=True, animations="disabled")
                    except Exception:
                        screenshot = None
                    return {
                        "name": app.name,
                        "url": app.url,
                        "status": "sleeping",
                        "reason": "Streamlit Community Cloud is reachable but the app remains asleep after the wake attempt.",
                        "wake_prompt_detected": True,
                        "wake_clicked": wake_clicked,
                        "screenshot": str(screenshot) if screenshot else None,
                    }

            if has_streamlit_access_error(page):
                views = capture_responsive_views(page, app)
                sign_in_required = has_streamlit_signin_prompt(page)
                return {
                    "name": app.name,
                    "url": app.url,
                    "status": (
                        "authentication_required"
                        if sign_in_required
                        else "access_or_deployment_unavailable"
                    ),
                    "reason": (
                        "Streamlit Community Cloud is asking the visitor to sign in; "
                        "the protected app UI is not publicly visible"
                        if sign_in_required
                        else "Streamlit reports that the app does not exist or the visitor has no access"
                    ),
                    "responsive": views,
                }

            if has_legacy_app_title(page, app):
                views = capture_responsive_views(page, app)
                return {
                    "name": app.name,
                    "url": app.url,
                    "status": "stale_deployment",
                    "reason": (
                        f"hosted page title still shows legacy version "
                        f"{app.legacy_heading!r}; expected {app.expected_heading!r}"
                    ),
                    "responsive": views,
                    "final_url": page.url,
                }

            readiness = wait_for_app(page, app)
            if readiness == "sleeping":
                ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
                screenshot = (
                    ARTIFACT_DIR / f"{slug(app.name)}-sleeping.png"
                )
                try:
                    page.screenshot(
                        path=str(screenshot),
                        full_page=True,
                        animations="disabled",
                    )
                except Exception:
                    screenshot = None
                return {
                    "name": app.name,
                    "url": app.url,
                    "status": "sleeping",
                    "reason": (
                        "Streamlit Community Cloud is reachable but remains "
                        "asleep after the wake attempt."
                    ),
                    "wake_prompt_detected": True,
                    "wake_control_rechecked": True,
                    "screenshot": str(screenshot) if screenshot else None,
                }
            if is_identity_provider_redirect(page.url):
                views = capture_responsive_views(page, app)
                return {
                    "name": app.name,
                    "url": app.url,
                    "status": "authentication_required",
                    "reason": "identity-provider redirect after app initialization",
                    "responsive": views,
                }

            if has_application_login_gate(page):
                views = capture_responsive_views(page, app)
                print(
                    f"{app.name}: application access gate detected; "
                    "protected UI not verified anonymously"
                )
                return {
                    "name": app.name,
                    "url": app.url,
                    "status": "authentication_required",
                    "reason": "application-level password or sign-in gate",
                    "responsive": views,
                }

            interaction = None
            app_surface = find_app_frame(page, app)
            if app.name == "LLM Provider Resilience Lab":
                run_button = app_surface.get_by_role(
                    "button", name=re.compile(r"run offline simulation", re.IGNORECASE)
                )
                # The page shell can render before Streamlit finishes
                # hydrating its widgets after a cold start. Wait for the
                # deterministic offline action rather than treating the shell
                # as an interactive app.
                try:
                    run_button.first.wait_for(state="visible", timeout=45_000)
                except Exception as exc:
                    raise RuntimeError(
                        "offline simulation action did not become visible "
                        "within the 45-second widget hydration window"
                    ) from exc
                run_button.first.click(timeout=15_000)
                app_surface.get_by_text("Simulation outcome", exact=True).wait_for(timeout=15_000)
                # Streamlit reruns the script after a button click. Reacquire the
                # app frame after the rerun so assertions do not read stale DOM.
                page.wait_for_timeout(1_500)
                app_surface = find_app_frame(page, app)
                result_text = app_surface.locator("body").inner_text()
                metric_labels = [
                    "Successful",
                    "Provider failures",
                    "Blocked by breaker",
                    "Final breaker state",
                ]
                visible_metric_labels = [
                    label for label in metric_labels if label in result_text
                ]
                if len(visible_metric_labels) < 4:
                    raise RuntimeError(
                        "offline simulation did not render all result labels; "
                        f"found {visible_metric_labels!r}"
                    )
                metric_count = len(visible_metric_labels)
                interaction = {
                    "status": "passed",
                    "scenario": "default healthy offline simulation",
                    "metric_count": metric_count,
                    "outcome_visible": True,
                }

            elif app.name == "Research Intelligence Workspace":
                ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
                synthetic_records = [
                    {
                        "id": "health-check-001",
                        "source": "synthetic-health-check",
                        "title": "Synthetic agentic systems and orchestration",
                        "text": "A synthetic example about agentic systems orchestration and reliable tool use.",
                        "authors": ["Synthetic Author A"],
                        "published_at": "2025-01-10T00:00:00Z",
                        "date_basis": "published_at",
                    },
                    {
                        "id": "health-check-002",
                        "source": "synthetic-health-check",
                        "title": "Synthetic LLM reliability evaluation",
                        "text": "A synthetic example about provider reliability, evaluation, and bounded timeouts.",
                        "authors": ["Synthetic Author B"],
                        "published_at": "2025-02-10T00:00:00Z",
                        "date_basis": "published_at",
                    },
                    {
                        "id": "health-check-003",
                        "source": "synthetic-health-check",
                        "title": "Synthetic database scheduling",
                        "text": "A synthetic example about database cache scheduling and storage.",
                        "authors": ["Synthetic Author C"],
                        "published_at": "2025-03-10T00:00:00Z",
                        "date_basis": "published_at",
                    },
                ]
                upload_path = ARTIFACT_DIR / "synthetic-research-health-check.jsonl"
                upload_path.write_text(
                    "".join(json.dumps(row) + "\n" for row in synthetic_records),
                    encoding="utf-8",
                )
                upload_input = app_surface.locator('input[type="file"]')
                if upload_input.count() == 0:
                    raise RuntimeError("research collection uploader is not present")
                upload_input.first.set_input_files(str(upload_path))
                app_surface.get_by_text("Evidence collection", exact=True).wait_for(timeout=20_000)
                query_input = app_surface.get_by_label("Research question or concept")
                # Streamlit tab markup and accessible roles can differ across
                # frontend releases. The prior role-based lookup produced a
                # false failure even when the Collection Search tab was visibly
                # rendered. Prefer the actual search control; only activate the
                # visible tab label when its content has not hydrated yet.
                try:
                    query_input.wait_for(state="visible", timeout=5_000)
                except PlaywrightTimeoutError:
                    # The deployed Streamlit app currently labels this tab
                    # "Search" (the sibling tab is "Collection"). Prefer its
                    # semantic tab role, then fall back to the exact visible
                    # label used by Streamlit's rendered markup.
                    tab_label = app_surface.get_by_role("tab", name="Search")
                    if not tab_label.count():
                        tab_label = app_surface.get_by_text("Search", exact=True)
                    if not tab_label.count() or not tab_label.first.is_visible():
                        raise RuntimeError("Search tab label is not visible")
                    tab_label.first.click(timeout=10_000)
                    query_input.wait_for(state="visible", timeout=30_000)
                query_input.fill("agentic systems orchestration")
                # Streamlit text_input applies the value on Enter; filling alone
                # leaves the previous empty-query state active.
                query_input.press("Enter")
                # Streamlit's dataframe DOM differs across frontend releases:
                # some versions render semantic table cells, others use virtualized
                # grid divs. Assert against the exact result text and explicitly
                # inspect every matching node for visibility rather than assuming
                # a particular HTML tag.
                result_text = "Synthetic agentic systems and orchestration"
                # Streamlit's virtualized dataframe may not expose cell text to
                # Playwright. The app also publishes the leading result as a
                # regular accessible caption; assert that stable user-facing
                # summary first, then retain the cell-text fallback for older
                # deployments.
                result_matches = app_surface.get_by_text(
                    re.compile(
                        rf"Top-ranked result:\\s*{re.escape(result_text)}",
                        re.IGNORECASE,
                    ),
                    exact=False,
                )
                cell_matches = app_surface.get_by_text(result_text, exact=True)
                result_visible = False
                result_deadline = time.monotonic() + 20
                while time.monotonic() < result_deadline and not result_visible:
                    for locator in (result_matches, cell_matches):
                        for match_index in range(locator.count()):
                            candidate = locator.nth(match_index)
                            try:
                                if candidate.is_visible():
                                    result_visible = True
                                    break
                            except Exception:
                                continue
                        if result_visible:
                            break
                    if not result_visible:
                        page.wait_for_timeout(500)
                if not result_visible:
                    raise RuntimeError(
                        "synthetic retrieval result was not visible in the accessible "
                        "top-ranked summary or dataframe cell after search"
                    )
                interaction = {
                    "status": "passed",
                    "scenario": "synthetic JSONL upload and explainable retrieval",
                    "synthetic_record_count": len(synthetic_records),
                    "retrieval_result_visible": True,
                }

            elif app.name == "Agentic AI Authority Simulator":
                scenario_selector = app_surface.get_by_role(
                    "combobox", name="Choose an authority scenario"
                )
                try:
                    scenario_selector.wait_for(state="visible", timeout=45_000)
                except Exception as exc:
                    raise RuntimeError(
                        "authority scenario selector did not hydrate within "
                        "the 45-second widget readiness window"
                    ) from exc
                scenario_selector.click()
                app_surface.get_by_role(
                    "option", name="Self-approval attempt"
                ).click()
                app_surface.get_by_text("DENY", exact=True).first.wait_for(timeout=10_000)
                denial_visible = True
                scenario_selector.click()
                app_surface.get_by_role(
                    "option", name="Valid independently reviewed request"
                ).click()
                app_surface.get_by_text("ALLOW", exact=True).first.wait_for(timeout=10_000)
                interaction = {
                    "status": "passed",
                    "scenario": "synthetic self-approval denial and valid request allow",
                    "deny_result_visible": denial_visible,
                    "allow_result_visible": True,
                }

            views = capture_responsive_views(page, app, app_surface)
            overflows = {
                key: value["horizontal_overflow_px"]
                for key, value in views.items()
            }
            status = (
                "verified"
                if all(value <= MAX_DOCUMENT_OVERFLOW_PX for value in overflows.values())
                else "responsive_overflow"
            )
            result_status = (
                "responsive_overflow"
                if status == "responsive_overflow"
                else "rendered_title_only"
                if readiness == "title_only"
                else status
            )
            print(
                f"{app.name}: {result_status}; "
                f"desktop overflow={overflows['desktop']}px, "
                f"mobile overflow={overflows['mobile']}px"
            )
            result: dict[str, object] = {
                "name": app.name,
                "url": app.url,
                "status": result_status,
                "final_url": page.url,
                "responsive": views,
            }
            if interaction is not None:
                result["interaction"] = interaction
            if readiness == "title_only":
                result["reason"] = (
                    "The Streamlit app title rendered, but its required first-screen "
                    "controls did not become available; review the captured screenshots."
                    if app.name == "Research Intelligence Workspace"
                    else "Streamlit document title matches the app, but body text "
                    "selectors were unavailable; review the captured screenshots."
                )
            if has_live_feature_lock(page):
                result["feature_limit"] = (
                    "Groq live mode is locked because APP_ACCESS_PASSWORD is "
                    "not configured; the application UI is available."
                )
            if status != "verified":
                result["reason"] = (
                    f"document horizontal overflow exceeded "
                    f"{MAX_DOCUMENT_OVERFLOW_PX}px"
                )
            return result
        except (PlaywrightTimeoutError, RuntimeError) as exc:
            if is_identity_provider_redirect(page.url):
                return {
                    "name": app.name,
                    "url": app.url,
                    "status": "authentication_required",
                    "reason": "identity provider redirect during app initialization",
                }
            if has_streamlit_access_error(page):
                views = capture_responsive_views(page, app)
                sign_in_required = has_streamlit_signin_prompt(page)
                return {
                    "name": app.name,
                    "url": app.url,
                    "status": (
                        "authentication_required"
                        if sign_in_required
                        else "access_or_deployment_unavailable"
                    ),
                    "reason": (
                        "Streamlit Community Cloud is asking the visitor to sign in; "
                        "the protected app UI is not publicly visible"
                        if sign_in_required
                        else "Streamlit reports that the app does not exist or the visitor has no access"
                    ),
                    "responsive": views,
                }
            if has_legacy_app_title(page, app):
                views = capture_responsive_views(page, app)
                return {
                    "name": app.name,
                    "url": app.url,
                    "status": "stale_deployment",
                    "reason": (
                        f"hosted page title still shows legacy version "
                        f"{app.legacy_heading!r}; expected {app.expected_heading!r}"
                    ),
                    "responsive": views,
                    "final_url": page.url,
                }
            if has_application_login_gate(page):
                diagnostics = capture_failure_diagnostics(page, app, attempt, exc)
                return {
                    "name": app.name,
                    "url": app.url,
                    "status": "authentication_required",
                    "reason": "application-level password or sign-in gate",
                    "diagnostics": diagnostics,
                }
            diagnostics = capture_failure_diagnostics(page, app, attempt, exc)
            last_error = RuntimeError(
                f"{exc}; page title={diagnostics['page_title']!r}; "
                f"page text={diagnostics['page_text']!r}"
            )
            print(
                f"{app.name}: attempt {attempt}/{MAX_ATTEMPTS} did not become ready; "
                f"page title={diagnostics['page_title']!r}; "
                f"page text={diagnostics['page_text']!r}; "
                f"screenshot={diagnostics['screenshot'] or 'unavailable'}",
                file=sys.stderr,
            )
            if attempt < MAX_ATTEMPTS:
                time.sleep(RETRY_DELAY_SECONDS)
        finally:
            context.close()

    raise RuntimeError(
        f"{app.name} failed browser readiness after {MAX_ATTEMPTS} attempts: "
        f"{last_error}"
    )


def main() -> int:
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []
    results: list[dict[str, object]] = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for app in APPS:
                try:
                    result = visit_app(browser, app)
                    results.append(result)
                    if result["status"] in {
                        "responsive_overflow",
                        "authentication_required",
                        "access_or_deployment_unavailable",
                        "stale_deployment",
                        "rendered_title_only",
                    }:
                        failures.append(f"{app.name}: {result['status']}")
                except Exception as exc:  # report every failed surface in one run
                    failures.append(f"{app.name}: {exc}")
                    results.append(
                        {
                            "name": app.name,
                            "url": app.url,
                            "status": "failed",
                            "reason": f"{type(exc).__name__}: {exc}",
                        }
                    )
        finally:
            browser.close()

    verified = sum(item["status"] == "verified" for item in results)
    gated = sum(item["status"] == "authentication_required" for item in results)
    unavailable = sum(
        item["status"] == "access_or_deployment_unavailable" for item in results
    )
    title_only = sum(item["status"] == "rendered_title_only" for item in results)
    stale = sum(item["status"] == "stale_deployment" for item in results)
    sleeping = sum(item["status"] == "sleeping" for item in results)
    report = {
        "schema_version": 1,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "summary": {
            "surfaces": len(APPS),
            "verified": verified,
            "authentication_required": gated,
            "access_or_deployment_unavailable": unavailable,
            "rendered_title_only": title_only,
            "stale_deployment": stale,
            "sleeping": sleeping,
            "failed_or_overflow": len(failures),
        },
        "results": results,
    }
    (ARTIFACT_DIR / "report.json").write_text(
        json.dumps(report, indent=2) + "\n",
        encoding="utf-8",
    )

    interactive_passed = count_passed_interactions(results)
    print(
        f"Public UI smoke summary: {verified} verified, "
        f"{gated} authentication-gated, {unavailable} unavailable, "
        f"{title_only} title-only rendered, {stale} stale deployments, "
        f"{sleeping} sleeping, {len(failures)} failed/overflow; "
        f"{interactive_passed} interactive scenario checks passed."
    )
    if gated:
        print(
            "Authentication-gated surfaces are reachable but their protected "
            "application UI was not inspected. Use a dedicated synthetic health "
            "account to verify authenticated screens."
        )
    if failures:
        print("Public UI smoke checks failed:", file=sys.stderr)
        for failure in failures:
            print(f"- {failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
