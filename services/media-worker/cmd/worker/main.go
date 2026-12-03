package main

import (
	"context"
	"crypto/tls"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"

	"github.com/Yanyi-He/coan/services/media-worker/internal/control"
	"github.com/Yanyi-He/coan/services/media-worker/internal/pipeline"
	"github.com/Yanyi-He/coan/services/media-worker/internal/worker"
	"github.com/aws/aws-sdk-go-v2/aws"
	"github.com/aws/aws-sdk-go-v2/credentials"
	"github.com/aws/aws-sdk-go-v2/service/s3"
	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promhttp"
	"github.com/segmentio/kafka-go"
	"github.com/segmentio/kafka-go/sasl/plain"
)

func required(name string) string {
	value := os.Getenv(name)
	if value == "" {
		slog.Error("missing configuration", "name", name)
		os.Exit(1)
	}
	return value
}
func fallback(name, value string) string {
	if got := os.Getenv(name); got != "" {
		return got
	}
	return value
}

func main() {
	slog.SetDefault(slog.New(slog.NewJSONHandler(os.Stdout, nil)))
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()
	api := control.New(required("MEDIA_API_URL"), required("MEDIA_WORKER_SECRET"))
	bucket := fallback("MEDIA_S3_BUCKET", "coan-media")
	cfg := aws.Config{Region: fallback("MEDIA_S3_REGION", "us-east-1"), Credentials: credentials.NewStaticCredentialsProvider(required("MEDIA_S3_ACCESS_KEY"), required("MEDIA_S3_SECRET_KEY"), ""), RetryMaxAttempts: 3,
		RequestChecksumCalculation: aws.RequestChecksumCalculationWhenRequired, ResponseChecksumValidation: aws.ResponseChecksumValidationWhenRequired}
	storage := s3.NewFromConfig(cfg, func(options *s3.Options) {
		options.UsePathStyle = true
		if endpoint := os.Getenv("MEDIA_S3_ENDPOINT"); endpoint != "" {
			options.BaseEndpoint = aws.String(endpoint)
		}
	})
	brokers := strings.Split(required("MEDIA_KAFKA_BROKERS"), ",")
	dialer := &kafka.Dialer{Timeout: 10 * time.Second, DualStack: true}
	transport := &kafka.Transport{DialTimeout: 10 * time.Second}
	protocol := fallback("MEDIA_KAFKA_SECURITY_PROTOCOL", "PLAINTEXT")
	if protocol == "SSL" || protocol == "SASL_SSL" {
		dialer.TLS = &tls.Config{MinVersion: tls.VersionTLS12}
		transport.TLS = dialer.TLS
	}
	if strings.HasPrefix(protocol, "SASL") {
		mechanism := plain.Mechanism{Username: required("MEDIA_KAFKA_USERNAME"), Password: required("MEDIA_KAFKA_PASSWORD")}
		dialer.SASLMechanism = mechanism
		transport.SASL = mechanism
	}
	concurrency, err := strconv.Atoi(fallback("MEDIA_WORKER_CONCURRENCY", "1"))
	if err != nil || concurrency < 1 || concurrency > 16 {
		slog.Error("invalid worker concurrency")
		os.Exit(1)
	}
	registry := prometheus.NewRegistry()
	completed := prometheus.NewCounterVec(prometheus.CounterOpts{Name: "coan_media_jobs_total", Help: "Durably reported processing outcomes"}, []string{"outcome"})
	active := prometheus.NewGauge(prometheus.GaugeOpts{Name: "coan_media_jobs_active", Help: "In-flight processing attempts"})
	duration := prometheus.NewHistogram(prometheus.HistogramOpts{Name: "coan_media_processing_seconds", Help: "Processing duration", Buckets: []float64{1, 5, 15, 30, 60, 120, 300, 600}})
	registry.MustRegister(completed, active, duration, prometheus.NewGoCollector(), prometheus.NewProcessCollector(prometheus.ProcessCollectorOpts{}))
	mux := http.NewServeMux()
	mux.Handle("GET /metrics", promhttp.HandlerFor(registry, promhttp.HandlerOpts{}))
	mux.HandleFunc("GET /health/live", func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(http.StatusOK) })
	mux.HandleFunc("GET /health/ready", func(w http.ResponseWriter, r *http.Request) {
		check, cancel := context.WithTimeout(r.Context(), 3*time.Second)
		defer cancel()
		conn, err := dialer.DialContext(check, "tcp", brokers[0])
		if err != nil {
			http.Error(w, "broker unavailable", 503)
			return
		}
		conn.Close()
		w.WriteHeader(200)
	})
	server := &http.Server{Addr: fallback("MEDIA_METRICS_ADDR", "127.0.0.1:9095"), Handler: mux, ReadHeaderTimeout: 3 * time.Second, IdleTimeout: 30 * time.Second}
	go func() {
		if err := server.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			slog.Error("metrics server stopped")
			stop()
		}
	}()
	dlq := &kafka.Writer{Addr: kafka.TCP(brokers...), Topic: "coan.media.deadletter.v1", RequiredAcks: kafka.RequireAll, Transport: transport, BatchTimeout: 100 * time.Millisecond, WriteTimeout: 15 * time.Second}
	defer dlq.Close()
	runner := &worker.Runner{Control: api, Pipeline: &pipeline.Pipeline{S3: storage, Bucket: bucket, Scratch: fallback("MEDIA_SCRATCH_DIR", os.TempDir())}, DeadLetters: dlq, Completed: completed, Active: active, Duration: duration}
	var group sync.WaitGroup
	for i := 0; i < concurrency; i++ {
		group.Add(1)
		go func() {
			defer group.Done()
			for ctx.Err() == nil {
				reader := kafka.NewReader(kafka.ReaderConfig{Brokers: brokers, GroupID: fallback("MEDIA_KAFKA_GROUP", "coan-media-workers-v1"), Topic: "coan.media.jobs.v1", Dialer: dialer, MinBytes: 1, MaxBytes: 64 << 10, QueueCapacity: 1, MaxWait: time.Second, CommitInterval: 0})
				err := runner.Consume(ctx, reader)
				if ctx.Err() != nil {
					return
				}
				if err != nil {
					slog.Warn("consumer reconnecting")
				}
				select {
				case <-ctx.Done():
					return
				case <-time.After(2 * time.Second):
				}
			}
		}()
	}
	slog.Info("media worker started", "concurrency", concurrency, "metrics_addr", server.Addr)
	group.Wait()
	shutdown, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	server.Shutdown(shutdown)
	transport.CloseIdleConnections()
}
