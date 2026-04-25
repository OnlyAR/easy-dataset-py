FROM uv:python3.12-bookworm-slim
WORKDIR /app

# Copy project files
COPY pyproject.toml ./

# Install dependencies
RUN uv sync --no-cache

EXPOSE 5000

CMD ["uv", "run", "gunicorn", "--bind", "0.0.0.0:5000", "--workers", "4", "src.app:app"]