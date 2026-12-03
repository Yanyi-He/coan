// Package control speaks only the versioned worker control-plane API.
package control

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"
)

var ErrStaleLease = errors.New("stale processing lease")

type Claim struct {
	Acquired      bool   `json:"acquired"`
	JobID         string `json:"job_id"`
	VideoID       string `json:"video_id"`
	LeaseVersion  int64  `json:"lease_version"`
	LeaseSeconds  int    `json:"lease_seconds"`
	SourceKey     string `json:"source_key"`
	SourceETag    string `json:"source_etag"`
	SourceBytes   int64  `json:"source_bytes"`
	OutputPrefix  string `json:"output_prefix"`
	MaxDurationMS int64  `json:"max_duration_ms"`
}

type Rendition struct {
	Name      string `json:"name"`
	Width     int    `json:"width"`
	Height    int    `json:"height"`
	Bandwidth int    `json:"bandwidth"`
}

type Quality struct {
	SourceSHA256   string   `json:"source_sha256"`
	BlackSeconds   float64  `json:"black_seconds"`
	SilenceSeconds float64  `json:"silence_seconds"`
	Warnings       []string `json:"warnings"`
}

type Result struct {
	LeaseVersion int64       `json:"lease_version"`
	OutputPrefix string      `json:"output_prefix"`
	DurationMS   int64       `json:"duration_ms"`
	Width        int         `json:"width"`
	Height       int         `json:"height"`
	Renditions   []Rendition `json:"renditions"`
	Quality      Quality     `json:"quality"`
}

type Client struct {
	BaseURL string
	Secret  string
	HTTP    *http.Client
}

func New(base, secret string) *Client {
	return &Client{BaseURL: strings.TrimRight(base, "/"), Secret: secret, HTTP: &http.Client{
		Timeout:       15 * time.Second,
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}}
}

// Request never includes response bodies, bearer secrets or signed URLs in an error.
func (c *Client) Request(ctx context.Context, jobID, action string, body, result any) error {
	data, err := json.Marshal(body)
	if err != nil {
		return err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost,
		c.BaseURL+"/api/v1/media/internal/jobs/"+jobID+"/"+action, bytes.NewReader(data))
	if err != nil {
		return errors.New("invalid control endpoint")
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-Media-Worker-Key", c.Secret)
	response, err := c.HTTP.Do(req)
	if err != nil {
		return errors.New("control plane unavailable")
	}
	defer response.Body.Close()
	if response.StatusCode == http.StatusConflict {
		return ErrStaleLease
	}
	if response.StatusCode != http.StatusOK {
		return fmt.Errorf("control plane returned %d", response.StatusCode)
	}
	if result != nil {
		decoder := json.NewDecoder(io.LimitReader(response.Body, 1<<20))
		if decoder.Decode(result) != nil {
			return errors.New("invalid control response")
		}
	}
	return nil
}
