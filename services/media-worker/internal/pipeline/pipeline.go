// Package pipeline processes one fenced attempt with bounded bytes, time and subprocesses.
package pipeline

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/Yanyi-He/coan/services/media-worker/internal/control"
	"github.com/aws/aws-sdk-go-v2/aws"
	"github.com/aws/aws-sdk-go-v2/service/s3"
)

const MaxSourceBytes int64 = 256 << 20
const MaxWorkspaceBytes int64 = 512 << 20
const MaxArtifacts = 1000

type Pipeline struct {
	S3              *s3.Client
	Bucket, Scratch string
}

func (p *Pipeline) Run(parent context.Context, claim control.Claim) (control.Result, error) {
	result := control.Result{LeaseVersion: claim.LeaseVersion, OutputPrefix: claim.OutputPrefix}
	if claim.SourceBytes <= 0 || claim.SourceBytes > MaxSourceBytes || claim.SourceKey != "sources/"+claim.VideoID+"/original" ||
		claim.OutputPrefix != fmt.Sprintf("processed/%s/%s/%d/", claim.VideoID, claim.JobID, claim.LeaseVersion) {
		return result, ErrInvalidSource
	}
	ctx, cancel := context.WithTimeout(parent, 10*time.Minute)
	defer cancel()
	workspace, err := os.MkdirTemp(p.Scratch, "coan-video-")
	if err != nil {
		return result, ErrResourceLimit
	}
	defer os.RemoveAll(workspace)
	done := make(chan struct{})
	defer close(done)
	// A hard container/volume quota backs up this cooperative guard.
	go func() {
		ticker := time.NewTicker(500 * time.Millisecond)
		defer ticker.Stop()
		for {
			select {
			case <-done:
				return
			case <-ctx.Done():
				return
			case <-ticker.C:
				if err := checkWorkspace(workspace); err != nil {
					cancel()
					return
				}
			}
		}
	}()
	source := filepath.Join(workspace, "source")
	digest, err := p.download(ctx, claim, source)
	if err != nil {
		return result, err
	}
	info, err := probe(ctx, source, claim.MaxDurationMS)
	if err != nil {
		return result, err
	}
	output := filepath.Join(workspace, "output")
	if err = os.Mkdir(output, 0700); err != nil {
		return result, err
	}
	result.Renditions, err = encode(ctx, source, output, info)
	if err != nil {
		return result, err
	}
	result.Quality, err = detectQuality(ctx, source, info)
	if err != nil {
		return result, err
	}
	result.Quality.SourceSHA256 = digest
	result.Width, result.Height, result.DurationMS = info.Width, info.Height, info.DurationMS
	if err = checkWorkspace(workspace); err != nil {
		return result, err
	}
	err = filepath.WalkDir(output, func(path string, entry os.DirEntry, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		if entry.IsDir() {
			return nil
		}
		if entry.Type()&os.ModeSymlink != 0 {
			return ErrInvalidSource
		}
		relative, err := filepath.Rel(output, path)
		if err != nil {
			return err
		}
		file, err := os.Open(path)
		if err != nil {
			return err
		}
		defer file.Close()
		contentType := "video/mp2t"
		if strings.HasSuffix(path, ".m3u8") {
			contentType = "application/vnd.apple.mpegurl"
		}
		if strings.HasSuffix(path, ".jpg") {
			contentType = "image/jpeg"
		}
		_, err = p.S3.PutObject(ctx, &s3.PutObjectInput{Bucket: aws.String(p.Bucket), Key: aws.String(claim.OutputPrefix + filepath.ToSlash(relative)), Body: file, ContentType: aws.String(contentType), CacheControl: aws.String("private, max-age=60")})
		if err != nil {
			return errors.New("artifact_upload_failed")
		}
		return nil
	})
	return result, err
}

func (p *Pipeline) download(ctx context.Context, claim control.Claim, path string) (string, error) {
	response, err := p.S3.GetObject(ctx, &s3.GetObjectInput{Bucket: aws.String(p.Bucket), Key: aws.String(claim.SourceKey), IfMatch: aws.String(claim.SourceETag)})
	if err != nil {
		return "", errors.New("source_unavailable")
	}
	defer response.Body.Close()
	if response.ContentLength == nil || *response.ContentLength != claim.SourceBytes {
		return "", ErrInvalidSource
	}
	file, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return "", err
	}
	defer file.Close()
	hash := sha256.New()
	n, err := io.Copy(io.MultiWriter(file, hash), io.LimitReader(response.Body, claim.SourceBytes+1))
	if err != nil || n != claim.SourceBytes {
		return "", ErrInvalidSource
	}
	return hex.EncodeToString(hash.Sum(nil)), nil
}

func checkWorkspace(root string) error {
	var bytes int64
	files := 0
	return filepath.WalkDir(root, func(path string, entry os.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if entry.IsDir() {
			return nil
		}
		files++
		stat, err := entry.Info()
		if err != nil {
			return err
		}
		bytes += stat.Size()
		if bytes > MaxWorkspaceBytes || files > MaxArtifacts {
			return ErrResourceLimit
		}
		return nil
	})
}
