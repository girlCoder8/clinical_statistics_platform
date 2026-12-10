# Reproducible execution environment: pinned R + Python in one image.
# Build:  docker build -t csp:1.0.0 .
# Run:    docker run --rm -v "$PWD/outputs:/app/outputs" csp:1.0.0 csp pipeline
FROM rocker/r-ver:4.4.1

ENV DEBIAN_FRONTEND=noninteractive PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-pip python3-venv libsqlite3-dev \
    && rm -rf /var/lib/apt/lists/*

# R dependencies from a dated CRAN snapshot (rocker sets the Posit Package Manager snapshot)
RUN Rscript -e 'install.packages(c("DBI","RSQLite","yaml","jsonlite","nlme","emmeans","survival","testthat","mmrm"))'

WORKDIR /app
COPY pyproject.toml README.md ./
COPY python ./python
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install -e ".[dev]"
ENV PATH="/opt/venv/bin:$PATH"

COPY R ./R
RUN R CMD INSTALL R/cspR
COPY config ./config
COPY docs ./docs

CMD ["csp", "--help"]
