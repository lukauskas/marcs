# -- Data: unpack the API's precompiled files from marcs.for-web.tar.gz -----------------------
# Done in its own stage so that the tarball does not end up in a layer of the final image.
FROM python:3.14-slim-trixie AS data

ARG MARCS_DATA_FILE
COPY $MARCS_DATA_FILE /tmp/marcsimport/marcs-data-file.tar.gz
RUN mkdir /precompiled \
    && tar -xzf /tmp/marcsimport/marcs-data-file.tar.gz -C /tmp/marcsimport output/web/api/precompiled \
    && mv /tmp/marcsimport/output/web/api/precompiled/* /precompiled/

# -- API -------------------------------------------------------------------------------------
FROM python:3.14-slim-trixie

# Non-root user, uid/gid 101 as in the nginx-unprivileged image
RUN groupadd --system --gid 101 fastapi \
    && useradd --system --uid 101 --gid fastapi --home-dir /var/cache/fastapi --create-home \
               --shell /usr/sbin/nologin fastapi

# Python dependencies, pinned with hashes (see requirements.in for how to regenerate)
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

COPY --from=data --chown=101:0 /precompiled /precompiled

COPY ./app /app
WORKDIR /app
ENV PYTHONPATH=/app \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

ARG BUILD_DATE
ARG COMMIT

LABEL org.label-schema.vcs-ref="$COMMIT" \
      org.label-schema.build-date="$BUILD_DATE"

RUN mkdir /build && python -c "import pickle; f = open('/build/info.pickle', 'wb'); pickle.dump(dict(date='$BUILD_DATE', commit='$COMMIT'), f, protocol=pickle.HIGHEST_PROTOCOL); f.close()"

ENV TCP_PORT=8080
EXPOSE 8080

USER 101

# Same start-up as the previous base image (bynect/hypercorn-fastapi): hypercorn with the
# environment-driven config in app/hypercorn_conf.py (TCP_PORT, WEB_CONCURRENCY, LOG_LEVEL, ...)
CMD ["hypercorn", "-c", "file:/app/hypercorn_conf.py", "main:app"]
