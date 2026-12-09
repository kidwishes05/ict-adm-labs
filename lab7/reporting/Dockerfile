FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1

COPY server.py .
RUN python -m py_compile server.py

CMD ["python", "server.py"]
