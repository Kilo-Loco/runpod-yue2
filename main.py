"""YuE2 song generation as a Runpod Flash app.

Deploy with ``rp flash deploy`` (or try it with ``rp flash dev main.py``).
The Streamlit frontend (app.py) calls the deployed ``generate_song`` queue endpoint.
"""
import runpod

APP_NAME = "yue2"

# Weights are staged on the host before the worker starts, so cold starts skip the download.
YUE_MODEL = runpod.Model("m-a-p/YuE2-3B")

# Pure-Python wheel from the YuE2 release (Flash builds wheel-only). It pins torch, which the
# Flash GPU images already ship, so torch is left out of the build artifact automatically.
YUE_WHEEL = (
    "https://github.com/multimodal-art-projection/YuE/releases/download/"
    "yue2-v0.1.6/yue2_infer-0.1.6-py3-none-any.whl"
)

app = runpod.App(APP_NAME)

# One loaded pipeline per worker process; reused across jobs while the worker stays warm.
_pipeline = None


def _get_pipeline():
    global _pipeline
    if _pipeline is None:
        from yue2 import YuE2Pipeline  # imported on the worker only

        _pipeline = YuE2Pipeline.from_pretrained(
            "m-a-p/YuE2-3B", vae="m-a-p/YuE2-Vae", device="cuda", progress=False
        )
    return _pipeline


def _to_mp3(audio, sample_rate: int, bitrate: str) -> bytes:
    import subprocess
    import tempfile
    from pathlib import Path

    import soundfile as sf

    with tempfile.TemporaryDirectory() as d:
        wav, mp3 = Path(d, "song.wav"), Path(d, "song.mp3")
        sf.write(wav, audio, sample_rate, subtype="PCM_24")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav),
             "-codec:a", "libmp3lame", "-b:a", bitrate, str(mp3)],
            check=True,
        )
        return mp3.read_bytes()


@app.queue(
    name="generate_song",
    # BF16 GPUs with >= 24 GB VRAM: RTX 4090, RTX 5090, A40/A6000
    gpu=[runpod.GpuGroup.ADA_24, runpod.GpuGroup.ADA_32_PRO, runpod.GpuGroup.AMPERE_48],
    workers=(0, 2),                          # scale to zero when idle
    idle_timeout=300,                        # keep the loaded model warm for 5 min
    execution_timeout_ms=30 * 60 * 1000,
    container_disk_gb=60,
    min_cuda_version="12.8",
    model=YUE_MODEL,
    dependencies=[YUE_WHEEL, "soundfile"],
    system_dependencies=["ffmpeg"],
)
def generate_song(
    style: str,
    lyrics: str = "",
    cot: str = "full",
    seed: int = 831001,
    mp3_bitrate: str = "192k",
):
    """Generate a song and return it as base64-encoded MP3 (Flash results must be JSON)."""
    import base64

    style, lyrics = (style or "").strip(), (lyrics or "").strip()
    if not style:
        raise ValueError("'style' is required")
    if cot not in ("full", "melody", "off"):
        raise ValueError("'cot' must be one of: full, melody, off")

    song = _get_pipeline()(style=style, lyrics=lyrics, cot=cot, seed=int(seed))
    mp3 = _to_mp3(song.audio, song.sample_rate, mp3_bitrate)
    return {
        "audio_base64": base64.b64encode(mp3).decode("ascii"),
        "format": "mp3",
        "duration_seconds": len(song.audio) / song.sample_rate,
        "truncated": any(song.truncated.values()),
        "seed": int(seed),
    }


@runpod.local_entrypoint
def main():
    """`rp flash dev main.py` smoke test: generates a short song and writes song.mp3."""
    import base64

    out = generate_song.remote(
        style="English, warm piano pop, expressive female voice, acoustic piano, 88 BPM",
        lyrics="[Verse]\nNeon fades along the lane\nFootsteps keep the time of rain",
    )
    with open("song.mp3", "wb") as f:
        f.write(base64.b64decode(out["audio_base64"]))
    print(f"Wrote song.mp3 ({out['duration_seconds']:.0f}s, truncated={out['truncated']})")
