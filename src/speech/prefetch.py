"""Make sure speech-to-text is ready before the demo starts (called by scripts/run_demo.sh).

    python -m speech.prefetch

Downloads the Whisper model in STT_MODEL once (about 1.6 GB, Hugging Face cache or a
local folder) so that the first spoken question does not wait for the download.
Retries an interrupted download (event Wi-Fi). Exit code 0 when STT is ready,
1 otherwise; run_demo.sh then starts the demo without speech input.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from speech import stt

ATTEMPTS = 5


def main() -> int:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        print("faster-whisper is not installed: pip install --no-deps faster-whisper==1.2.1")
        return 1

    name = stt.model_name()
    if Path(name).expanduser().is_dir():
        print(f"Whisper model found: {name}")
        return 0

    from huggingface_hub import snapshot_download

    for attempt in range(1, ATTEMPTS + 1):
        try:
            path = snapshot_download(name)
            print(f"Whisper model ready: {name} ({path})")
            return 0
        except Exception as exc:  # noqa: BLE001 - network errors: retry, then give up without crashing
            print(f"Whisper download attempt {attempt}/{ATTEMPTS} failed: {type(exc).__name__}: {exc}")
            time.sleep(min(5 * attempt, 20))
    return 1


if __name__ == "__main__":
    sys.exit(main())
