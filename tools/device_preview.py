"""Build and serve a disposable HOWL preview for desktop and phone testing."""

import argparse
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="Use your LAN IP for phone testing")
    parser.add_argument("--port", type=int, default=5178)
    args = parser.parse_args()

    with TemporaryDirectory(prefix="howl-device-") as directory:
        root = Path(directory).resolve()
        web = root / "web"
        origin = f"http://{args.host}:{args.port}"
        # Set these before importing the API. Never read or modify developer or
        # production databases, load privileged credentials, or notify Discord.
        os.environ.update(
            DATABASE_URL=f"sqlite:///{root / 'preview.db'}",
            HOWL_LOAD_DOTENV="0",
            DISCORD_WEBHOOK_URL="",
            AUTH_SECRET="",
            EVALUATOR_SECRET="",
            HOWL_ORIGINS=origin,
            VITE_API_URL="/api",
        )
        subprocess.run(
            ["npm", "run", "build", "--", "--outDir", str(web), "--emptyOutDir"],
            cwd=ROOT / "frontend",
            check=True,
        )

        import uvicorn
        from fastapi import HTTPException
        from fastapi.responses import FileResponse
        from fastapi.staticfiles import StaticFiles
        from sqlalchemy.orm import Session

        from backend.main import app, engine
        from backend.models import Issue
        from backend.routes.auth import player_for_name
        from backend.run_record import publish_run, record_fields
        from backend.storage import prepare_application
        from core_engine.submission import verify_submission

        try:
            prepare_application(engine)
            with Session(engine) as db, db.begin():
                for alias in ("Staging Fox", "Staging Owl"):
                    player = player_for_name(db, alias)
                    result = verify_submission(3, 1, [{"t": "c", "v": [[1, 0]]}], claimed_score=2)
                    publish_run(
                        db, result, record_fields(result, player.id, "player", alias), alias
                    )
                result = verify_submission(1, 1, [], claimed_score=1)
                publish_run(
                    db, result, record_fields(result, "system:god", "system", "god"), "computer"
                )
                result = verify_submission(
                    4, 1, [{"t": "c", "v": [[1, 0]]}, {"t": "c", "v": [[2, 0]]}], claimed_score=3
                )
                publish_run(
                    db,
                    result,
                    record_fields(result, "ai:alphawolf0.1", "evaluator", "AI · alphawolf0.1"),
                    "computer",
                )
                db.add(
                    Issue(
                        type="Feature Request",
                        description="Synthetic staging report",
                        created_by="Staging Fox",
                    )
                )

            app.mount("/assets", StaticFiles(directory=web / "assets"))

            @app.get("/{route:path}")
            def spa(route: str):
                if route.startswith("api/"):
                    raise HTTPException(404)
                target = (web / route).resolve()
                if target.is_relative_to(web) and target.is_file():
                    return FileResponse(target)
                return FileResponse(web / "index.html")

            print(f"Open {origin}/ on your device. Press Ctrl+C to stop the preview.", flush=True)
            uvicorn.run(app, host=args.host, port=args.port, access_log=False)
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
