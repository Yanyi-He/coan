package pipeline

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"math"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"time"
)

var ErrInvalidSource = errors.New("invalid_source")
var ErrResourceLimit = errors.New("resource_limit")

// cappedBuffer bounds process diagnostics; raw diagnostics never enter API errors or logs.
type cappedBuffer struct {
	bytes.Buffer
	limit int
}

func (b *cappedBuffer) Write(p []byte) (int, error) {
	if b.Len()+len(p) > b.limit {
		return 0, ErrResourceLimit
	}
	return b.Buffer.Write(p)
}

func command(ctx context.Context, name string, args ...string) ([]byte, []byte, error) {
	cmd := exec.CommandContext(ctx, name, args...)
	cmd.WaitDelay = 3 * time.Second
	// Do not inherit storage/broker/control-plane credentials into a media parser process.
	cmd.Env = []string{"PATH=" + os.Getenv("PATH"), "LANG=C", "HOME=/nonexistent"}
	stdout := &cappedBuffer{limit: 1 << 20}
	stderr := &cappedBuffer{limit: 64 << 10}
	cmd.Stdout, cmd.Stderr = stdout, stderr
	err := cmd.Run()
	return stdout.Bytes(), stderr.Bytes(), err
}

type probeDocument struct {
	Format struct {
		Duration string `json:"duration"`
		Name     string `json:"format_name"`
	} `json:"format"`
	Streams []struct {
		Type      string `json:"codec_type"`
		Width     int    `json:"width"`
		Height    int    `json:"height"`
		FrameRate string `json:"r_frame_rate"`
		SideData  []struct {
			Rotation float64 `json:"rotation"`
		} `json:"side_data_list"`
	} `json:"streams"`
}

type MediaInfo struct {
	Width, Height int
	DurationMS    int64
	HasAudio      bool
}

func parseProbe(data []byte, maxDurationMS int64) (MediaInfo, error) {
	var doc probeDocument
	if json.Unmarshal(data, &doc) != nil {
		return MediaInfo{}, ErrInvalidSource
	}
	if !strings.Contains(doc.Format.Name, "mp4") && !strings.Contains(doc.Format.Name, "mov") && !strings.Contains(doc.Format.Name, "matroska") && !strings.Contains(doc.Format.Name, "webm") {
		return MediaInfo{}, ErrInvalidSource
	}
	seconds, err := strconv.ParseFloat(doc.Format.Duration, 64)
	if err != nil || math.IsNaN(seconds) || math.IsInf(seconds, 0) || seconds <= 0 || seconds*1000 > float64(maxDurationMS) {
		return MediaInfo{}, ErrInvalidSource
	}
	info := MediaInfo{DurationMS: int64(seconds * 1000)}
	for _, stream := range doc.Streams {
		if stream.Type == "audio" {
			info.HasAudio = true
		}
		if stream.Type == "video" && info.Width == 0 {
			info.Width, info.Height = stream.Width, stream.Height
			for _, side := range stream.SideData {
				if math.Mod(math.Abs(side.Rotation), 180) == 90 {
					info.Width, info.Height = info.Height, info.Width
					break
				}
			}
			parts := strings.Split(stream.FrameRate, "/")
			if len(parts) == 2 {
				n, _ := strconv.ParseFloat(parts[0], 64)
				d, _ := strconv.ParseFloat(parts[1], 64)
				if d > 0 && n/d > 120 {
					return MediaInfo{}, ErrResourceLimit
				}
			}
		}
	}
	if info.Width < 16 || info.Height < 16 || info.Width > 4096 || info.Height > 4096 || int64(info.Width)*int64(info.Height) > 4096*2160 {
		return MediaInfo{}, ErrResourceLimit
	}
	return info, nil
}

func probe(ctx context.Context, source string, maxDurationMS int64) (MediaInfo, error) {
	output, _, err := command(ctx, "ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe", "-show_format", "-show_streams", "-of", "json", source)
	if err != nil {
		return MediaInfo{}, ErrInvalidSource
	}
	return parseProbe(output, maxDurationMS)
}
