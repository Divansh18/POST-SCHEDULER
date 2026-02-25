import os
import re
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import (
    TimeoutError as PlaywrightTimeoutError,
    Error as PlaywrightError,
    Page,
    sync_playwright,
)

# --------------------------------------------------------------------------- #
# Environment & Paths
# --------------------------------------------------------------------------- #

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def load_env() -> None:
    """Load environment variables from .env files if present."""
    for env_path in (PROJECT_ROOT / ".env", PROJECT_ROOT / "backend" / ".env"):
        if env_path.exists():
            load_dotenv(dotenv_path=env_path, override=False)


load_env()


def resolve_storage_state_path() -> Path:
    """Return the path where Playwright should persist authenticated storage."""
    storage_path = PROJECT_ROOT / "data" / "playwright_storage.json"
    storage_path.parent.mkdir(parents=True, exist_ok=True)
    return storage_path


def resolve_screenshot_path() -> Path:
    """Return the destination path for the post-login screenshot."""
    screenshot_path = PROJECT_ROOT / "data" / "screenshots" / "instagram_home.png"
    screenshot_path.parent.mkdir(parents=True, exist_ok=True)
    return screenshot_path


# --------------------------------------------------------------------------- #
# Configuration & selectors
# --------------------------------------------------------------------------- #

LOGIN_URL = "https://www.instagram.com/accounts/login/"
HOME_URL = "https://www.instagram.com/"
HOME_URL_PATTERN = re.compile(r"^https://www\.instagram\.com/(?:\?.*|\Z)")
LOGIN_REDIRECT_PATTERN = re.compile(
    r"^https://www\.instagram\.com/(?:accounts/onetap/.*|\?.*|\Z)"
)
ONETAP_URL_PATTERN = re.compile(r"^https://www\.instagram\.com/accounts/onetap/")
DEFAULT_TIMEOUT_MS = 30_000

USERNAME_SELECTOR = 'input[name="username"]'
PASSWORD_SELECTOR = 'input[name="password"]'
SUBMIT_SELECTOR = 'button[type="submit"]'
ACCEPT_COOKIES_SELECTOR = 'button:has-text("Allow all cookies")'
SAVE_LOGIN_SAVE_SELECTOR = 'button:has-text("Save info")'
SAVE_LOGIN_NOT_NOW_SELECTOR = 'button:has-text("Not Now")'
NOTIFICATIONS_NOT_NOW_SELECTOR = 'button:has-text("Not Now")'


# --------------------------------------------------------------------------- #
# Utilities
# --------------------------------------------------------------------------- #

def headless_mode() -> bool:
    """Determine whether Playwright should run headlessly (default False)."""
    raw = os.getenv("PLAYWRIGHT_HEADLESS", "false").strip().lower()
    return raw in {"true", "1", "yes", "on"}


def fetch_credentials() -> tuple[str, str]:
    """Fetch Instagram credentials from environment variables."""
    username = (
        os.getenv("INSTAGRAM_USERNAME")
        or os.getenv("SOCIAL_USERNAME")
        or os.getenv("USERNAME")
    )
    password = (
        os.getenv("INSTAGRAM_PASSWORD")
        or os.getenv("SOCIAL_PASSWORD")
        or os.getenv("PASSWORD")
    )

    if not username or not password:
        raise RuntimeError(
            "Instagram credentials not found. Set INSTAGRAM_USERNAME and "
            "INSTAGRAM_PASSWORD (or SOCIAL_USERNAME and SOCIAL_PASSWORD)."
        )

    return username, password


def dismiss_dialog(page: Page, selector: str, timeout: int = 5_000) -> None:
    """Attempt to dismiss a dialog if it appears."""
    try:
        locator = page.locator(selector)
        locator.first.click(timeout=timeout)
    except (PlaywrightTimeoutError, PlaywrightError):
        pass


# --------------------------------------------------------------------------- #
# Login flow
# --------------------------------------------------------------------------- #

def run_flow() -> None:
    """Launch Chromium headlessly and log into Instagram."""
    username, password = fetch_credentials()
    screenshot_path = resolve_screenshot_path()
    storage_state_path = resolve_storage_state_path()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=headless_mode())

        context_kwargs = {}
        if storage_state_path.exists():
            context_kwargs["storage_state"] = str(storage_state_path)

        context = browser.new_context(**context_kwargs)
        page = context.new_page()

        try:
            page.goto(HOME_URL, wait_until="domcontentloaded", timeout=DEFAULT_TIMEOUT_MS)

            already_logged_in = False
            if context_kwargs:
                try:
                    page.get_by_role("link", name="Home", exact=True).wait_for(timeout=5_000)
                    already_logged_in = True
                except PlaywrightTimeoutError:
                    pass

            if already_logged_in:
                page.wait_for_load_state("networkidle")
                page.screenshot(path=str(screenshot_path), full_page=True)
                return

            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=DEFAULT_TIMEOUT_MS)

            dismiss_dialog(page, ACCEPT_COOKIES_SELECTOR)

            username_present = False
            try:
                page.wait_for_selector(USERNAME_SELECTOR, timeout=5_000)
                username_present = True
            except PlaywrightTimeoutError:
                pass

            if username_present:
                page.fill(USERNAME_SELECTOR, username, timeout=DEFAULT_TIMEOUT_MS)
                page.fill(PASSWORD_SELECTOR, password, timeout=DEFAULT_TIMEOUT_MS)
                page.click(SUBMIT_SELECTOR, timeout=DEFAULT_TIMEOUT_MS)
                try:
                    page.wait_for_url(LOGIN_REDIRECT_PATTERN, timeout=DEFAULT_TIMEOUT_MS)
                except PlaywrightTimeoutError:
                    pass

            if ONETAP_URL_PATTERN.match(page.url):
                dismissed = False
                try:
                    page.locator(SAVE_LOGIN_SAVE_SELECTOR).first.click(timeout=5_000)
                    dismissed = True
                except PlaywrightTimeoutError:
                    pass

                if not dismissed:
                    dismiss_dialog(page, SAVE_LOGIN_NOT_NOW_SELECTOR, timeout=5_000)

                try:
                    page.wait_for_url(HOME_URL_PATTERN, timeout=DEFAULT_TIMEOUT_MS)
                except PlaywrightTimeoutError:
                    pass
            else:
                try:
                    page.wait_for_url(HOME_URL_PATTERN, timeout=DEFAULT_TIMEOUT_MS)
                except PlaywrightTimeoutError:
                    pass

            try:
                page.wait_for_selector(
                    'nav[role="navigation"]', timeout=DEFAULT_TIMEOUT_MS
                )
            except PlaywrightTimeoutError:
                pass

            dismiss_dialog(page, NOTIFICATIONS_NOT_NOW_SELECTOR, timeout=10_000)
            try:
                page.wait_for_load_state("networkidle")
            except PlaywrightTimeoutError:
                pass
            context.storage_state(path=str(storage_state_path))
            page.screenshot(path=str(screenshot_path), full_page=True)
        except PlaywrightTimeoutError as exc:
            raise RuntimeError("Instagram login automation timed out.") from exc
        finally:
            context.close()
            browser.close()


def main() -> None:
    """CLI entry point."""
    run_flow()


if __name__ == "__main__":
    main()

