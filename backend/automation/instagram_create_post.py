import os
from functools import lru_cache
from pathlib import Path
from time import sleep
from typing import Iterable, Optional

from dotenv import load_dotenv
from playwright.sync_api import (
    TimeoutError as PlaywrightTimeoutError,
    Error as PlaywrightError,
    FileChooser,
    Page,
    sync_playwright,
)

from .instagram_login import (
    HOME_URL,
    SAVE_LOGIN_NOT_NOW_SELECTOR,
    SAVE_LOGIN_SAVE_SELECTOR,
    dismiss_dialog,
    headless_mode,
    resolve_storage_state_path,
    run_flow as ensure_login_flow,
)

# --------------------------------------------------------------------------- #
# Environment handling
# --------------------------------------------------------------------------- #

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def load_env() -> None:
    """Load environment variables from project-level .env files."""
    for env_path in (PROJECT_ROOT / ".env", PROJECT_ROOT / "backend" / ".env"):
        if env_path.exists():
            load_dotenv(dotenv_path=env_path, override=False)


load_env()


# --------------------------------------------------------------------------- #
# Selectors & configuration
# --------------------------------------------------------------------------- #

NEW_POST_TRIGGER_ROLE = ("link", "Create")
FILE_INPUT_SELECTOR = 'input[type="file"]'
NEXT_BUTTON_SELECTOR = 'button:has-text("Next")'
NEXT_BUTTON_ROLE = ("button", "Next")
SHARE_BUTTON_ROLE = ("button", "Share")
CAPTION_TEXTAREA_SELECTORS: Iterable[str] = (
    'textarea[aria-label="Write a caption…"]',
    'textarea[aria-label="Write a caption..."]',
    'div[aria-label="Write a caption…"][role="textbox"]',
    'div[aria-label="Write a caption..."][role="textbox"]',
)
CAPTION_CONFIRM_SELECTOR = 'article:has(span:has-text("{caption}"))'

DEFAULT_CAPTION = os.getenv("INSTAGRAM_CAPTION", "chilling")
DEFAULT_TIMEOUT_MS = 30_000


def headless_mode() -> bool:
    """Return whether the browser should run headlessly (default False)."""
    raw = os.getenv("PLAYWRIGHT_HEADLESS", "false").strip().lower()
    return raw in {"true", "1", "yes", "on"}


# --------------------------------------------------------------------------- #
# Path helpers
# --------------------------------------------------------------------------- #

def resolve_image_path(override: Optional[Path] = None) -> Path:
    """Return the image file path to upload."""
    if override is not None:
        return override

    primary = PROJECT_ROOT / "image.png"
    fallback = PROJECT_ROOT / "images" / "image.png"

    if primary.exists():
        return primary
    if fallback.exists():
        return fallback

    raise FileNotFoundError(
        "image.png not found at project root or images/. Provide the asset before posting."
    )


def resolve_screenshot_path() -> Path:
    """Location for the final confirmation screenshot."""
    path = PROJECT_ROOT / "data" / "screenshots" / "instagram_post.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


# --------------------------------------------------------------------------- #
# Runtime helpers
# --------------------------------------------------------------------------- #

def ensure_authenticated_storage() -> Path:
    """Guarantee storage state exists by logging in if needed."""
    storage_path = resolve_storage_state_path()
    if storage_path.exists():
        return storage_path

    ensure_login_flow()
    if not storage_path.exists():
        raise RuntimeError("Failed to establish Instagram session storage.")
    return storage_path


def click_role_if_present(
    page: Page, role_name: str, label: str, timeout: int = 5_000, exact: bool = True
) -> bool:
    """Click an element identified by role and label if it appears."""
    try:
        page.get_by_role(role_name, name=label, exact=exact).click(timeout=timeout)
        return True
    except PlaywrightTimeoutError:
        return False


def fill_caption_textarea(page: Page, text: str) -> None:
    """Fill the caption textarea, tolerating both ASCII and ellipsis variants."""
    for selector in CAPTION_TEXTAREA_SELECTORS:
        try:
            locator = page.locator(selector)
            locator.wait_for(timeout=5_000)
            try:
                locator.fill(text)
            except PlaywrightError:
                locator.click()
                page.keyboard.insert_text(text)
            return
        except PlaywrightTimeoutError:
            continue
    raise RuntimeError("Unable to locate the caption textarea.")


def upload_media_via_dialog(page: Page, image_path: str) -> bool:
    """Attempt to upload media by clicking the 'Select from computer' button."""
    try:
        with page.expect_file_chooser(timeout=5_000) as chooser_info:
            clicked = click_role_if_present(
                page, "button", "Select from computer", timeout=5_000, exact=False
            )
            if not clicked:
                return False
        file_chooser: FileChooser = chooser_info.value
        file_chooser.set_files(image_path)
        return True
    except PlaywrightTimeoutError:
        return False


def upload_media(page: Page, image_path: str) -> None:
    """Upload the desired media into the Instagram composer."""
    if upload_media_via_dialog(page, image_path):
        return

    page.wait_for_selector(
        FILE_INPUT_SELECTOR, state="attached", timeout=DEFAULT_TIMEOUT_MS
    )
    page.set_input_files(FILE_INPUT_SELECTOR, image_path)


def click_next_button(page: Page) -> bool:
    """Advance the creation wizard by clicking the Next button if visible."""
    role_name, label = NEXT_BUTTON_ROLE
    try:
        button = page.get_by_role(role_name, name=label, exact=True)
        button.wait_for(timeout=DEFAULT_TIMEOUT_MS)
        button.click()
        return True
    except PlaywrightTimeoutError:
        try:
            page.wait_for_selector(NEXT_BUTTON_SELECTOR, timeout=DEFAULT_TIMEOUT_MS)
            page.locator(NEXT_BUTTON_SELECTOR).click()
            return True
        except PlaywrightTimeoutError:
            return False


def is_share_button_visible(page: Page) -> bool:
    """Return True if the Share button is currently visible."""
    role_name, share_label = SHARE_BUTTON_ROLE
    try:
        return page.get_by_role(role_name, name=share_label, exact=True).is_visible()
    except PlaywrightError:
        return False


def advance_to_caption_step(page: Page) -> None:
    """
    Walk through the Instagram creation wizard until the caption textarea is available.
    """
    for _ in range(3):
        if is_share_button_visible(page):
            break
        if not click_next_button(page):
            break
        sleep(0.5)


def handle_save_info_prompt(page: Page) -> None:
    """Handle the save-login prompt if it appears."""
    try:
        if "accounts/onetap" in page.url:
            try:
                page.locator(SAVE_LOGIN_SAVE_SELECTOR).first.click(timeout=5_000)
            except PlaywrightTimeoutError:
                dismiss_dialog(page, SAVE_LOGIN_NOT_NOW_SELECTOR, timeout=5_000)
            try:
                page.wait_for_url(HOME_URL, timeout=DEFAULT_TIMEOUT_MS)
            except PlaywrightTimeoutError:
                pass
    except PlaywrightError:
        pass


def run_flow(
    *,
    caption: Optional[str] = None,
    image: Optional[Path] = None,
) -> None:
    """Complete Instagram new post workflow headlessly."""
    image_path = resolve_image_path(image)  # Validate early
    storage_path = ensure_authenticated_storage()
    screenshot_path = resolve_screenshot_path()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=headless_mode())
        context = browser.new_context(storage_state=str(storage_path))
        page = context.new_page()

        try:
            page.goto(HOME_URL, wait_until="domcontentloaded", timeout=DEFAULT_TIMEOUT_MS)
            handle_save_info_prompt(page)

            if not is_share_button_visible(page):
                trigger_role, trigger_label = NEW_POST_TRIGGER_ROLE
                trigger_locator = page.get_by_role(
                    trigger_role, name=trigger_label, exact=False
                )
                trigger_locator.wait_for(timeout=DEFAULT_TIMEOUT_MS)
                trigger_locator.click(timeout=DEFAULT_TIMEOUT_MS)

            upload_media(page, str(image_path))

            advance_to_caption_step(page)

            caption_text = caption if caption is not None else DEFAULT_CAPTION
            fill_caption_textarea(page, caption_text)

            share_role, share_label = SHARE_BUTTON_ROLE
            share_button = page.get_by_role(share_role, name=share_label, exact=True)
            share_button.wait_for(timeout=DEFAULT_TIMEOUT_MS)
            share_button.click()

            page.wait_for_load_state("networkidle")

            try:
                caption_confirmation_selector = CAPTION_CONFIRM_SELECTOR.format(
                    caption=caption_text
                )
                page.wait_for_selector(
                    caption_confirmation_selector, timeout=DEFAULT_TIMEOUT_MS
                )
            except PlaywrightTimeoutError:
                pass

            page.screenshot(path=str(screenshot_path), full_page=True)
        finally:
            context.storage_state(path=str(storage_path))
            context.close()
            browser.close()


def main() -> None:
    """CLI entry point."""
    run_flow()


if __name__ == "__main__":
    main()

