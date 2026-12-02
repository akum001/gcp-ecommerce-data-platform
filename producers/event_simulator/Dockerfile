FROM python:3.11-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

# Run as non-root user for container security best practice
RUN useradd --create-home appuser
USER appuser

ENTRYPOINT ["python", "main.py"]