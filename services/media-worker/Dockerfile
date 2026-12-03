# syntax=docker/dockerfile:1.7
FROM golang:1.27.4-bookworm AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN --mount=type=cache,target=/go/pkg/mod go mod download
COPY . .
RUN --mount=type=cache,target=/go/pkg/mod --mount=type=cache,target=/root/.cache/go-build CGO_ENABLED=0 go build -trimpath -o /media-worker ./cmd/worker

FROM build AS test
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
RUN --mount=type=cache,target=/go/pkg/mod --mount=type=cache,target=/root/.cache/go-build go test -race ./...

FROM debian:bookworm-slim AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates curl && rm -rf /var/lib/apt/lists/* && useradd --uid 10001 --create-home media
COPY --from=build /media-worker /usr/local/bin/media-worker
USER 10001:10001
WORKDIR /work
ENV MEDIA_SCRATCH_DIR=/work MEDIA_METRICS_ADDR=0.0.0.0:9095
EXPOSE 9095
ENTRYPOINT ["media-worker"]
