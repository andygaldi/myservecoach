FROM python:3.12-slim

WORKDIR /app

# ultralytics and rtmlib depend on opencv-python (GUI build), so pip installs it
# even if requirements name the headless build. Its cv2 import needs these shared libraries.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libxcb1 libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY rules.json .
COPY drills.json .
COPY pros/ ./pros/
COPY static/ ./static/

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
