"""Streamlit frontend for generating songs with YuE2 on Runpod Serverless."""
import random

import streamlit as st

from yue_client import ConfigError, GenerationError, generate_song

st.set_page_config(page_title="YuE2 Song Generator", page_icon="🎵")
st.title("🎵 YuE2 Song Generator")
st.caption(
    "Runs YuE2 on a Runpod Flash endpoint. A cold start can take a few minutes, "
    "and generating a song takes a few more. Keep this tab open while it runs."
)

DEFAULT_LYRICS = """[Verse]
Neon fades along the lane
Footsteps keep the time of rain
Fold the night and leave it here
Morning has a sky to clear

[Chorus]
Let the day come into view
Every road begins with you
Hold a little room for light
We will sing beyond the night"""

style = st.text_area(
    "Style",
    "English, warm piano pop, expressive female voice, acoustic piano, rounded bass and light drums, 88 BPM",
    help="Genre, instruments, vocal character, language and tempo.",
)
lyrics = st.text_area(
    "Lyrics", DEFAULT_LYRICS, height=300,
    help="Use section tags like [Verse] and [Chorus]. Leave empty for instrumental.",
)

with st.expander("Advanced"):
    cot = st.selectbox(
        "Planning mode", ["full", "melody", "off"],
        help="full = melody + chords plan, melody = melody only, off = direct generation.",
    )
    if "seed" not in st.session_state:
        st.session_state.seed = 831001
    if st.button("🎲 Random seed"):
        st.session_state.seed = random.randint(0, 2**31 - 1)
    seed = st.number_input("Seed", min_value=0, max_value=2**31 - 1, key="seed", step=1)

if st.button("Generate song", type="primary", disabled=not style.strip()):
    st.session_state.pop("song", None)
    try:
        with st.status("Submitting job…", expanded=True) as box:
            song = generate_song(
                style.strip(), lyrics.strip(), cot, int(seed),
                on_status=lambda s: box.update(label=f"Job status: {s}"),
            )
            box.update(label="Done", state="complete", expanded=False)
        st.session_state.song = song
    except ConfigError as e:
        st.error(f"Configuration error: {e}")
    except GenerationError as e:
        st.error(f"Generation failed: {e}")
    except Exception as e:  # network / SDK errors
        st.error(f"Unexpected error: {e}")

song = st.session_state.get("song")
if song:
    st.success(f"Generated {song.duration:.0f}s of audio (seed {song.seed})")
    if song.truncated:
        st.warning("The model hit a token limit; the song may end abruptly.")
    st.audio(song.mp3, format="audio/mpeg")
    st.download_button(
        "⬇️ Download MP3", song.mp3, file_name=f"yue2_{song.seed}.mp3", mime="audio/mpeg"
    )
