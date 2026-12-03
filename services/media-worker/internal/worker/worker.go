// Package worker coordinates leases and explicit Kafka acknowledgements.
package worker

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"log/slog"
	"time"

	"github.com/Yanyi-He/coan/services/media-worker/internal/control"
	"github.com/google/uuid"
	"github.com/prometheus/client_golang/prometheus"
	"github.com/segmentio/kafka-go"
)

type Processor interface {
	Run(context.Context, control.Claim) (control.Result, error)
}
type Runner struct {
	Control     *control.Client
	Pipeline    Processor
	DeadLetters *kafka.Writer
	Completed   *prometheus.CounterVec
	Duration    prometheus.Histogram
	Active      prometheus.Gauge
}
type envelope struct {
	Schema  int    `json:"schema_version"`
	Type    string `json:"event_type"`
	JobID   string `json:"job_id"`
	VideoID string `json:"video_id"`
}

func Decode(data []byte) (string, error) {
	var event envelope
	if json.Unmarshal(data, &event) != nil || event.Schema != 1 || event.Type != "video.processing.requested" {
		return "", errors.New("invalid_envelope")
	}
	if _, err := uuid.Parse(event.JobID); err != nil {
		return "", errors.New("invalid_job_id")
	}
	if _, err := uuid.Parse(event.VideoID); err != nil {
		return "", errors.New("invalid_video_id")
	}
	return event.JobID, nil
}
func (r *Runner) Consume(ctx context.Context, reader *kafka.Reader) error {
	defer reader.Close()
	for {
		message, err := reader.FetchMessage(ctx)
		if err != nil {
			return err
		}
		jobID, decodeErr := Decode(message.Value)
		for attempt := 0; ; attempt++ {
			if ctx.Err() != nil {
				return ctx.Err()
			}
			if decodeErr != nil {
				err = r.deadLetter(ctx, message)
			} else {
				err = r.process(ctx, jobID)
			}
			if err == nil || errors.Is(err, control.ErrStaleLease) {
				break
			}
			// Retain this offset; never commit a later one past an unresolved API failure.
			slog.Warn("media attempt not acknowledged", "job_id", jobID, "retry", attempt)
			timer := time.NewTimer(time.Duration(min(30, 1<<min(attempt, 5))) * time.Second)
			select {
			case <-ctx.Done():
				timer.Stop()
				return ctx.Err()
			case <-timer.C:
			}
		}
		if err := reader.CommitMessages(ctx, message); err != nil {
			return err
		}
	}
}
func (r *Runner) deadLetter(ctx context.Context, message kafka.Message) error {
	digest := sha256.Sum256(message.Value)
	body, _ := json.Marshal(map[string]any{"schema_version": 1, "event_id": uuid.NewString(), "event_type": "broker.message.rejected",
		"source_topic": message.Topic, "partition": message.Partition, "offset": message.Offset, "payload_sha256": hex.EncodeToString(digest[:])})
	// Raw poison payloads and credentials never enter logs or dead letters.
	return r.DeadLetters.WriteMessages(ctx, kafka.Message{Key: []byte(message.Topic), Value: body})
}
func (r *Runner) process(parent context.Context, jobID string) error {
	var claim control.Claim
	if err := r.Control.Request(parent, jobID, "claim", struct{}{}, &claim); err != nil {
		return err
	}
	if !claim.Acquired {
		return nil
	}
	if claim.LeaseSeconds < 15 || claim.LeaseVersion < 1 || claim.JobID != jobID {
		return errors.New("invalid_claim")
	}
	ctx, cancel := context.WithCancel(parent)
	heartbeatDone := make(chan struct{})
	defer func() { cancel(); <-heartbeatDone }()
	go func() {
		defer close(heartbeatDone)
		ticker := time.NewTicker(time.Duration(claim.LeaseSeconds/3) * time.Second)
		defer ticker.Stop()
		for {
			select {
			case <-ctx.Done():
				return
			case <-ticker.C:
				if err := r.Control.Request(ctx, jobID, "heartbeat", map[string]any{"lease_version": claim.LeaseVersion}, nil); err != nil {
					cancel()
					return
				}
			}
		}
	}()
	r.Active.Inc()
	defer r.Active.Dec()
	started := time.Now()
	result, err := r.Pipeline.Run(ctx, claim)
	r.Duration.Observe(time.Since(started).Seconds())
	if parent.Err() != nil {
		return parent.Err()
	}
	if err == nil && ctx.Err() == nil {
		err = r.Control.Request(ctx, jobID, "complete", result, nil)
		if err == nil {
			r.Completed.WithLabelValues("ready").Inc()
		}
		return err
	}
	code := "processing_failed"
	if errors.Is(err, context.Canceled) || ctx.Err() != nil {
		code = "lease_or_shutdown_cancelled"
	}
	reportCtx, stop := context.WithTimeout(parent, 15*time.Second)
	defer stop()
	err = r.Control.Request(reportCtx, jobID, "fail", map[string]any{"lease_version": claim.LeaseVersion, "error_code": code}, nil)
	if err == nil {
		r.Completed.WithLabelValues("retry_or_failed").Inc()
	}
	return err
}
