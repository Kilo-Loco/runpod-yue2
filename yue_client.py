"""Client for the deployed YuE2 Flash app (see main.py), used by the Streamlit frontend."""
import base64
import os
import time
from dataclasses import dataclass
from typing import Callable, Optional

from dotenv import load_dotenv

load_dotenv()  # RUNPOD_API_KEY etc. come from .env

FAILED_STATES = {"FAILED", "CANCELLED", "TIMED_OUT"}
POLL_SECONDS = 3


class ConfigError(RuntimeError):
    pass


class GenerationError(RuntimeError):
    pass


@dataclass
class Song:
    mp3: bytes
    duration: float
    truncated: bool
    seed: int


def _queue():
    import runpod

    key = os.getenv("RUNPOD_API_KEY", "").strip()
    if not key or key.startswith("your_"):
        raise ConfigError("RUNPOD_API_KEY is not set in .env")
    runpod.api_key = key
    return runpod.Queue(
        app=os.getenv("YUE_APP_NAME", "yue2").strip() or "yue2",
        name=os.getenv("YUE_RESOURCE_NAME", "generate_song").strip() or "generate_song",
        env=os.getenv("YUE_FLASH_ENV", "").strip() or None,
    )


def generate_song(
    style: str,
    lyrics: str = "",
    cot: str = "full",
    seed: int = 831001,
    on_status: Optional[Callable[[str], None]] = None,
) -> Song:
    """Submit a job to the Flash endpoint, poll until it finishes, and return the MP3."""
    from runpod.apps.errors import AppError, EndpointNotFound

    timeout = float(os.getenv("JOB_TIMEOUT_SECONDS", "1800"))
    try:
        job = _queue().spawn(style=style, lyrics=lyrics, cot=cot, seed=int(seed))
    except EndpointNotFound as e:
        raise ConfigError(
            f"{e}. Deploy the app first with `rp flash deploy` "
            "(or set YUE_APP_NAME / YUE_FLASH_ENV in .env)."
        ) from e

    started, last = time.time(), None
    try:
        while True:
            status = job.status()
            if status != last:
                last = status
                if on_status:
                    on_status(status)
            if status == "COMPLETED":
                break
            if status in FAILED_STATES:
                detail = ""
                try:
                    job.result(timeout=30)
                except AppError as e:
                    detail = f": {e}"
                except Exception:
                    pass
                raise GenerationError(f"Job {status}{detail}")
            if time.time() - started > timeout:
                raise GenerationError(f"Timed out after {int(timeout)}s")
            time.sleep(POLL_SECONDS)
        out = job.result(timeout=60)
    except BaseException:
        # Includes Streamlit stop/rerun: don't leave a GPU job running (and billing).
        if not job.done:
            try:
                job.cancel()
            except Exception:
                pass
        raise

    return Song(
        mp3=base64.b64decode(out["audio_base64"]),
        duration=float(out.get("duration_seconds", 0.0)),
        truncated=bool(out.get("truncated")),
        seed=int(out.get("seed", seed)),
    )
