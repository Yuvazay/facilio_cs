FROM python:3.12-slim

# DejaVu gives the PDF a full Unicode font (·, ~, curly quotes).
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY skills ./skills
COPY src ./src
COPY config ./config
COPY .streamlit ./.streamlit
COPY app.py .

RUN useradd --create-home app && mkdir -p /app/output && chown app /app/output
USER app
EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
