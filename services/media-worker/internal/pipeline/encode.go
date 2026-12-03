package pipeline

import (
	"context"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"

	"github.com/Yanyi-He/coan/services/media-worker/internal/control"
)

// Ladder uses the short edge, preserving vertical-video orientation without upscaling.
func Ladder(info MediaInfo) []control.Rendition {
	short := min(info.Width, info.Height)
	targets := []int{}
	for _, n := range []int{360, 720, 1080} {
		if n <= short {
			targets = append(targets, n)
		}
	}
	if len(targets) == 0 {
		targets = append(targets, short/2*2)
	}
	result := []control.Rendition{}
	for _, n := range targets {
		w, h := n, n
		if info.Width >= info.Height {
			w = int(float64(info.Width)*float64(n)/float64(info.Height)) / 2 * 2
		} else {
			h = int(float64(info.Height)*float64(n)/float64(info.Width)) / 2 * 2
		}
		bandwidth := 800000
		if n >= 720 {
			bandwidth = 2200000
		}
		if n >= 1080 {
			bandwidth = 4200000
		}
		result = append(result, control.Rendition{Name: fmt.Sprintf("%dp", n), Width: w, Height: h, Bandwidth: bandwidth})
	}
	return result
}

func encode(ctx context.Context, source, output string, info MediaInfo) ([]control.Rendition, error) {
	rungs := Ladder(info)
	var master strings.Builder
	master.WriteString("#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-INDEPENDENT-SEGMENTS\n")
	for _, rung := range rungs {
		dir := filepath.Join(output, rung.Name)
		if err := os.MkdirAll(dir, 0700); err != nil {
			return nil, err
		}
		bitrate := rung.Bandwidth - 128000
		args := []string{"-nostdin", "-y", "-v", "error", "-filter_threads", "1", "-threads", "2", "-protocol_whitelist", "file,pipe", "-i", source,
			"-map", "0:v:0", "-map", "0:a:0?", "-vf", fmt.Sprintf("scale=%d:%d,setsar=1", rung.Width, rung.Height),
			"-c:v", "libx264", "-preset", "veryfast", "-profile:v", "main", "-pix_fmt", "yuv420p", "-threads", "2",
			"-b:v", strconv.Itoa(bitrate), "-maxrate", strconv.Itoa(bitrate), "-bufsize", strconv.Itoa(bitrate * 2),
			"-force_key_frames", "expr:gte(t,n_forced*4)", "-sc_threshold", "0", "-c:a", "aac", "-b:a", "96000", "-ac", "2",
			"-f", "hls", "-hls_time", "4", "-hls_list_size", "0", "-hls_playlist_type", "vod", "-hls_flags", "independent_segments+temp_file",
			"-hls_segment_filename", filepath.Join(dir, "seg_%05d.ts"), filepath.Join(dir, "index.m3u8")}
		if _, _, err := command(ctx, "ffmpeg", args...); err != nil {
			return nil, fmt.Errorf("encode_failed: %w", err)
		}
		fmt.Fprintf(&master, "#EXT-X-STREAM-INF:BANDWIDTH=%d,RESOLUTION=%dx%d\n%s/index.m3u8\n", rung.Bandwidth, rung.Width, rung.Height, rung.Name)
	}
	w := min(info.Width, 640) / 2 * 2
	h := int(float64(w)*float64(info.Height)/float64(info.Width)) / 2 * 2
	at := math.Min(float64(info.DurationMS)/3000, 1)
	if _, _, err := command(ctx, "ffmpeg", "-nostdin", "-y", "-v", "error", "-threads", "2", "-filter_threads", "1", "-protocol_whitelist", "file,pipe",
		"-ss", fmt.Sprintf("%.3f", at), "-i", source, "-frames:v", "1", "-vf", fmt.Sprintf("scale=%d:%d", w, h), filepath.Join(output, "poster.jpg")); err != nil {
		return nil, fmt.Errorf("poster_failed: %w", err)
	}
	if err := os.WriteFile(filepath.Join(output, "master.m3u8"), []byte(master.String()), 0600); err != nil {
		return nil, err
	}
	return rungs, nil
}

var blackDuration = regexp.MustCompile(`black_duration:([0-9.]+)`)
var silenceDuration = regexp.MustCompile(`silence_duration: ([0-9.]+)`)

func detectQuality(ctx context.Context, source string, info MediaInfo) (control.Quality, error) {
	args := []string{"-nostdin", "-v", "info", "-nostats", "-threads", "2", "-filter_threads", "1", "-protocol_whitelist", "file,pipe", "-i", source,
		"-vf", "blackdetect=d=1:pix_th=0.10"}
	if info.HasAudio {
		args = append(args, "-af", "silencedetect=n=-45dB:d=2")
	}
	args = append(args, "-f", "null", "-")
	_, diagnostics, err := command(ctx, "ffmpeg", args...)
	if err != nil {
		return control.Quality{}, fmt.Errorf("quality_failed: %w", err)
	}
	return parseQuality(string(diagnostics), info), nil
}

func parseQuality(diagnostics string, info MediaInfo) control.Quality {
	quality := control.Quality{Warnings: []string{}}
	for _, m := range blackDuration.FindAllStringSubmatch(diagnostics, -1) {
		n, _ := strconv.ParseFloat(m[1], 64)
		quality.BlackSeconds += n
	}
	for _, m := range silenceDuration.FindAllStringSubmatch(diagnostics, -1) {
		n, _ := strconv.ParseFloat(m[1], 64)
		quality.SilenceSeconds += n
	}
	seconds := float64(info.DurationMS) / 1000
	if quality.BlackSeconds > seconds*.15 {
		quality.Warnings = append(quality.Warnings, "black_frames")
	}
	if quality.SilenceSeconds > seconds*.5 {
		quality.Warnings = append(quality.Warnings, "extended_silence")
	}
	if !info.HasAudio {
		quality.Warnings = append(quality.Warnings, "no_audio")
	}
	return quality
}
