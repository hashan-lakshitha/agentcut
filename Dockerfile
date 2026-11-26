FROM python:3.12-slim-bookworm AS sinhaspeech-builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1

RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu \
    torch \
    "transformers>=4.45" \
    "ctranslate2>=4.6.3" \
    huggingface-hub \
    safetensors

RUN ct2-transformers-converter \
    --model SinhaSpeech/whisper-small-sinhala-run12-best \
    --output_dir /opt/sinhaspeech-small-ct2 \
    --copy_files preprocessor_config.json tokenizer_config.json \
    --quantization float16 \
    && python -c "\
from pathlib import Path; \
from transformers import WhisperTokenizerFast; \
out = Path('/opt/sinhaspeech-small-ct2'); \
WhisperTokenizerFast.from_pretrained('SinhaSpeech/whisper-small-sinhala-run12-best').save_pretrained(str(out)); \
assert (out / 'model.bin').exists(), 'Missing model.bin'; \
assert (out / 'config.json').exists(), 'Missing config.json'; \
assert (out / 'vocabulary.json').exists() or (out / 'vocabulary.txt').exists(), 'Missing vocabulary'; \
assert (out / 'tokenizer.json').exists(), 'Missing tokenizer.json'; \
assert (out / 'preprocessor_config.json').exists(), 'Missing preprocessor_config.json'; \
print('Verified CT2 model files:', sorted(p.name for p in out.iterdir()))"


FROM node:22-alpine AS frontend-builder

WORKDIR /frontend
COPY frontend/package.json ./
RUN npm install --no-audit --no-fund
COPY frontend ./
RUN npm run build


FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    DEBIAN_FRONTEND=noninteractive \
    LD_LIBRARY_PATH="/usr/local/lib/python3.12/site-packages/nvidia/cublas/lib:/usr/local/lib/python3.12/site-packages/nvidia/cudnn/lib:/usr/local/cuda/lib64" \
    NVIDIA_DRIVER_CAPABILITIES="compute,utility,video"

RUN apt-get update && apt-get install -y --no-install-recommends \
    fontconfig \
    fonts-noto-core \
    fonts-noto-extra \
    fonts-dejavu-core \
    curl \
    ca-certificates \
    git \
    xz-utils \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && fc-cache -fv

# Install modern FFmpeg (7+/8.x GPL build with libass, harfbuzz, libx264, h264_nvenc, sidechaincompress)
RUN curl -fsSL "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz" -o /tmp/ffmpeg.tar.xz \
    && tar -xJf /tmp/ffmpeg.tar.xz -C /usr/local/bin --strip-components=2 --wildcards '*/bin/ffmpeg' '*/bin/ffprobe' \
    && chmod +x /usr/local/bin/ffmpeg /usr/local/bin/ffprobe \
    && rm -f /tmp/ffmpeg.tar.xz

# Install DeepFilterNet3 static Linux binary for zero-PyTorch-bloat AI voice denoising
RUN curl -fsSL "https://github.com/Rikorose/DeepFilterNet/releases/download/v0.5.6/deep-filter-0.5.6-x86_64-unknown-linux-musl" -o /usr/local/bin/deep-filter \
    && chmod +x /usr/local/bin/deep-filter

# Download OpenCV YuNet ONNX face detector for speaker eye-line detection & 9:16 tracking
RUN mkdir -p /app/models \
    && curl -fsSL "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx" -o /app/models/face_detection_yunet_2023mar.onnx

# Copy baked University of Moratuwa SinhaSpeech CTranslate2 model from Stage 1
COPY --from=sinhaspeech-builder /opt/sinhaspeech-small-ct2 /app/models/sinhaspeech-small-ct2

WORKDIR /app

COPY pyproject.toml README.md ./
RUN pip install --no-cache-dir \
    "fastapi>=0.115.0" \
    "python-multipart>=0.0.9" \
    "mcp>=1.27.0,<2" \
    "faster-whisper>=1.2.1" \
    "nvidia-cublas-cu12" \
    "nvidia-cudnn-cu12" \
    "yt-dlp>=2024.10.0" \
    "pillow>=10.0" \
    "fonttools>=4.50" \
    "numpy>=1.26" \
    "opencv-python-headless>=4.10.0" \
    "edge-tts>=7.0.0" \
    "opentimelineio>=0.18.0" \
    "requests>=2.32.0" \
    "uvicorn>=0.30" \
    "starlette>=0.40" \
    "httpx>=0.27" \
    "pytest>=8.0" \
    "playwright>=1.49.0"

# Install headless Chromium for deterministic HTML frame(t) motion-graphics overlays
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

COPY --from=frontend-builder /frontend/dist /app/frontend_dist
COPY app ./app
COPY fonts ./fonts
COPY tests ./tests
COPY AGENTS.md ./AGENTS.md

RUN pip install --no-cache-dir --no-deps -e . \
    && fc-cache -fv /app/fonts \
    && mkdir -p /data/video /data/downloads

EXPOSE 8891

CMD ["python", "-m", "app.server"]
