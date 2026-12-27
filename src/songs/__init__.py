def main() -> None:
    """Full app: serves the built React UI and opens the browser."""
    from .app import run

    run()


def api() -> None:
    """API only (used by `npm run dev` alongside the Vite dev server)."""
    from .app import run

    run(open_browser=False)
