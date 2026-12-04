# Pythia on a Hugging Face Space (Docker SDK, free cpu-basic). See README.md next to this file.
# The Space repo holds only this Dockerfile and README.md; the code comes from the public GitHub
# repo at the commit in PYTHIA_REF. To deploy a new state of main, change PYTHIA_REF and push.
# API keys are Space secrets (LLM_API_KEY, FALLBACK_API_KEY), never in this file.

# --- Stage 1: Flix (Swiss German Whisper) to CTranslate2, int8 -----------------------------------
FROM python:3.14-slim AS flix
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir "ctranslate2==4.9.1" "transformers==5.26.0" huggingface_hub
RUN ct2-transformers-converter --model Flix-AI/flix-swissgerman-full --output_dir /models/flix \
      --quantization int8 --copy_files tokenizer.json \
 && rm -rf /root/.cache/huggingface

# --- Stage 2: the app ------------------------------------------------------------------------------
FROM python:3.14-slim
ARG PYTHIA_REPO=https://github.com/Jessinhoo/pythia-hack-apertus-basel
ARG PYTHIA_REF=main
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/* \
 && useradd -m -u 1000 user
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH PYTHONUTF8=1 \
    HF_HOME=/home/user/.cache/huggingface
WORKDIR /home/user/app
RUN git init -q . && git remote add origin "$PYTHIA_REPO" \
 && git fetch -q --depth 1 origin "$PYTHIA_REF" && git checkout -q FETCH_HEAD
WORKDIR /home/user/app/src
RUN pip install --no-cache-dir --user torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir --user -r requirements.txt \
 && pip install --no-cache-dir --user --no-deps "faster-whisper==1.2.1"

COPY --from=flix --chown=user /models/flix /home/user/models/flix
RUN cp hosting/hf_space/flix_preprocessor_config.json /home/user/models/flix/preprocessor_config.json \
 && python -c "from huggingface_hub import snapshot_download as s; s('deepdml/faster-whisper-large-v3-turbo-ct2', local_dir='/home/user/models/turbo')"

# Settings without secrets (same as the team's .env). Keys come from the Space secrets.
ENV STT_MODEL=/home/user/models/turbo \
    STT_MODEL_DE=/home/user/models/flix \
    STT_DEVICE=cpu \
    LLM_BASE_URL=https://api.inference.cscs.ch/v1 \
    LLM_NAME=swiss-ai/Apertus-v1.5-70B \
    LLM_NAME_SMALL=swiss-ai/Apertus-v1.5-8B \
    FALLBACK_BASE_URL=https://gateway.keera.ch/api/v1 \
    FALLBACK_NAME=apertus-v1-5-70b \
    FALLBACK_NAME_SMALL=apertus-v1-5-8b

# Knowledge index and bge-m3 embeddings at build time (falls back to BM25 if this fails).
RUN python -m knowledge.ingest --if-stale || echo "WARNING: index not built, search uses BM25"

EXPOSE 7860
CMD ["python", "-m", "streamlit", "run", "app/streamlit_app.py", \
     "--server.port", "7860", "--server.address", "0.0.0.0", "--server.headless", "true", \
     "--server.enableCORS", "false", "--server.enableXsrfProtection", "false", \
     "--browser.gatherUsageStats", "false"]
