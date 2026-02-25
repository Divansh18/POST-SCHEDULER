import json
from datetime import datetime
from pathlib import Path
from typing import Optional

import typer

from .automation.instagram_create_post import run_flow as run_instagram_post
from .automation.instagram_login import run_flow as run_instagram_login

app = typer.Typer(help="Social Post Scheduler CLI")


@app.command("post-now")
def post_now_instagram(
    caption: Optional[str] = typer.Option(
        None,
        "--caption",
        "-c",
        help="Override caption text for this run.",
    ),
    image: Optional[Path] = typer.Option(
        None,
        "--image",
        "-i",
        exists=True,
        resolve_path=True,
        help="Override image path for this run.",
    ),
) -> None:
    """
    Publish a post to Instagram immediately using saved credentials.
    """
    typer.echo("Starting Instagram post automation...")
    try:
        run_instagram_post(caption=caption, image=image)
    except Exception as exc:  # noqa: BLE001
        typer.secho(f"Post failed: {exc}", fg=typer.colors.RED)
        raise typer.Exit(code=1) from exc
    typer.secho("Post completed successfully.", fg=typer.colors.GREEN)


@app.command("login")
def login_instagram() -> None:
    """
    Refresh the Instagram session storage without creating a post.
    """
    typer.echo("Refreshing Instagram login session...")
    try:
        run_instagram_login()
    except Exception as exc:  # noqa: BLE001
        typer.secho(f"Login flow failed: {exc}", fg=typer.colors.RED)
        raise typer.Exit(code=1) from exc
    typer.secho("Login refreshed successfully.", fg=typer.colors.GREEN)


@app.command("schedule")
def schedule_post(
    caption: str = typer.Option(..., "--caption", help="Caption text to schedule."),
    image: Path = typer.Option(
        Path("image.png"),
        "--image",
        exists=True,
        resolve_path=True,
        help="Path to the image file to schedule.",
    ),
    at: Optional[datetime] = typer.Option(
        None,
        "--at",
        formats=["%Y-%m-%dT%H:%M:%S"],
        help="ISO timestamp (UTC) when the post should go live.",
    ),
    platform: str = typer.Option(
        "instagram",
        "--platform",
        help="Target platform identifier.",
    ),
) -> None:
    """
    Store a post request in the local scheduler queue.
    """
    if at is None:
        typer.echo("No schedule time provided; defaulting to immediate dispatch.")
        at = datetime.utcnow()

    scheduled_item = {
        "caption": caption,
        "image": str(image),
        "platform": platform.lower(),
        "scheduled_at": at.isoformat(),
        "status": "pending",
    }

    queue_path = Path(__file__).resolve().parents[1] / "data" / "scheduled_posts.json"
    queue_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        existing = json.loads(queue_path.read_text()) if queue_path.exists() else []
    except json.JSONDecodeError:
        existing = []

    existing.append(scheduled_item)
    queue_path.write_text(json.dumps(existing, indent=2))

    typer.secho(
        f"Scheduled post stored ({platform}) for {scheduled_item['scheduled_at']}.",
        fg=typer.colors.GREEN,
    )


def main() -> None:
    app()


if __name__ == "__main__":
    main()

