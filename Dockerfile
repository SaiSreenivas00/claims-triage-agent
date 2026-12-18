FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY data ./data
RUN pip install --no-cache-dir ".[all]"
# Run as a non-root user
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser
ENTRYPOINT ["triage"]
CMD ["eval"]
