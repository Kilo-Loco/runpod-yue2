# YuE2 Song Generator

Generate songs with [YuE2](https://github.com/multimodal-art-projection/YuE) on a Runpod
[Flash](https://docs.runpod.io/sdk/overview) queue endpoint, from a Streamlit app that plays the
result and lets you download the MP3.

```
main.py         Flash app: `generate_song` queue endpoint (GPU worker running YuE2)
yue_client.py   Calls the deployed endpoint via runpod.Queue, polls, decodes the MP3
app.py          Streamlit UI
```

## Setup

Requires Python 3.10-3.14.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-app.txt
```

Put your Runpod API key in `.env` (git-ignored; `.env.example` is the committed template):

```
RUNPOD_API_KEY=...
```

## 1. Deploy the endpoint

```bash
rp login            # or rely on RUNPOD_API_KEY
rp flash deploy     # builds and creates the `yue2` app's `generate_song` endpoint
```

Try it first without a permanent deployment: `rp flash dev main.py` runs a short test song on a
temporary endpoint and writes `song.mp3`.

The worker uses a 24 GB+ BF16 GPU (RTX 4090 / 5090, A40 / A6000), scales to zero when idle, and
keeps the model warm for 5 minutes. The first request after idle has a cold start (a few minutes
while weights load); generating a song takes minutes more. Billing is per worker-second.

## 2. Run the app

```bash
streamlit run app.py
```

Enter a style and lyrics (with `[Verse]` / `[Chorus]` tags), click **Generate song**, then play or
download the MP3. Leave lyrics empty for instrumental.

## Notes

- `.env` is never sent to workers or included in deployments. Only the Streamlit app needs the API key.
- Closing or re-running the page mid-generation cancels the job so it doesn't keep billing.
- `.env` overrides: `YUE_APP_NAME`, `YUE_RESOURCE_NAME`, `YUE_FLASH_ENV`, `JOB_TIMEOUT_SECONDS`.
- Remove the deployment with `rp flash undeploy --app yue2`.
- YuE2 weights are CC BY-NC 4.0 with an additional creator permission; see the YuE2 license.
