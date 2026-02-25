import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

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


def resolve_image_path() -> Path:
    """Find the image to upload, preferring the project root copy."""
    root_image = PROJECT_ROOT / "image.png"
    images_dir_image = PROJECT_ROOT / "images" / "image.png"

    if root_image.exists():
        return root_image

    if images_dir_image.exists():
        return images_dir_image

    raise FileNotFoundError(
        "image.png not found in project root or images/ directory. "
        "Please provide the file before running automation."
    )


def resolve_screenshot_path() -> Path:
    """Return the filesystem path where the final screenshot is stored."""
    screenshot_path = PROJECT_ROOT / "data" / "screenshots" / "new_post.png"
    screenshot_path.parent.mkdir(parents=True, exist_ok=True)
    return screenshot_path


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

LOGIN_URL = "https://my-social-app.test/login"
CAPTION_TEXT = "chilling"

LOGIN_USERNAME_SELECTOR = 'input[name="username"]'
LOGIN_PASSWORD_SELECTOR = 'input[name="password"]'
LOGIN_SUBMIT_SELECTOR = 'button[type="submit"]'

CREATE_POST_BUTTON_SELECTOR = '[data-testid="create-post-button"]'
UPLOAD_INPUT_SELECTOR = 'input[type="file"]'
CAPTION_INPUT_SELECTOR = '[data-testid="caption-input"]'
SUBMIT_POST_SELECTOR = '[data-testid="submit-post"]'

DEFAULT_TIMEOUT_MS = 15_000


# --------------------------------------------------------------------------- #
# Core workflow
# --------------------------------------------------------------------------- #

def fetch_credentials() -> tuple[str, str]:
    """Load credentials from environment variables."""
    load_env()
    username = os.getenv("SOCIAL_USERNAME")
    password = os.getenv("SOCIAL_PASSWORD")

    if not username or not password:
        raise RuntimeError(
            "SOCIAL_USERNAME and/or SOCIAL_PASSWORD environment variables are missing."
        )

    return username, password


def run_flow() -> None:
    """Execute the Playwright automation that creates a new post."""
    username, password = fetch_credentials()
    image_path = resolve_image_path()
    screenshot_path = resolve_screenshot_path()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        try:
            page.goto(LOGIN_URL, wait_until="networkidle", timeout=DEFAULT_TIMEOUT_MS)
            page.fill(LOGIN_USERNAME_SELECTOR, username, timeout=DEFAULT_TIMEOUT_MS)
            page.fill(LOGIN_PASSWORD_SELECTOR, password, timeout=DEFAULT_TIMEOUT_MS)
            page.click(LOGIN_SUBMIT_SELECTOR, timeout=DEFAULT_TIMEOUT_MS)
            page.wait_for_load_state("networkidle")

            page.wait_for_selector(
                CREATE_POST_BUTTON_SELECTOR, timeout=DEFAULT_TIMEOUT_MS
            )
            page.click(CREATE_POST_BUTTON_SELECTOR, timeout=DEFAULT_TIMEOUT_MS)

            page.wait_for_selector(
                UPLOAD_INPUT_SELECTOR, timeout=DEFAULT_TIMEOUT_MS
            )
            page.set_input_files(UPLOAD_INPUT_SELECTOR, str(image_path))

            page.wait_for_selector(
                CAPTION_INPUT_SELECTOR, timeout=DEFAULT_TIMEOUT_MS
            )
            page.fill(CAPTION_INPUT_SELECTOR, CAPTION_TEXT, timeout=DEFAULT_TIMEOUT_MS)
            page.click(SUBMIT_POST_SELECTOR, timeout=DEFAULT_TIMEOUT_MS)

            page.wait_for_load_state("networkidle")
            page.wait_for_selector(
                CREATE_POST_BUTTON_SELECTOR, timeout=DEFAULT_TIMEOUT_MS
            )
            page.get_by_text(CAPTION_TEXT, exact=False).wait_for(
                timeout=DEFAULT_TIMEOUT_MS
            )

            page.screenshot(path=str(screenshot_path), full_page=True)
        except PlaywrightTimeoutError as exc:
            raise RuntimeError("Automation timed out during execution.") from exc
        finally:
            context.close()
            browser.close()


def main() -> None:
    """CLI entry point."""
    run_flow()


if __name__ == "__main__":
    main()

