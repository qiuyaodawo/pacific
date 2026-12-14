package media

import (
	"bytes"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestProxyRangeAndTokenValidation(t *testing.T) {
	proxy, err := NewProxy()
	if err != nil {
		t.Fatalf("NewProxy() error = %v", err)
	}
	defer func() {
		if err := proxy.Close(); err != nil {
			t.Errorf("Close() error = %v", err)
		}
	}()

	tmpDir := t.TempDir()
	videoPath := filepath.Join(tmpDir, "sample.mp4")

	payload := make([]byte, 4096)
	for i := range payload {
		payload[i] = byte(i % 251)
	}
	if err := os.WriteFile(videoPath, payload, 0o600); err != nil {
		t.Fatalf("WriteFile() error = %v", err)
	}

	// Reject directory and non-existent file.
	if _, err := proxy.Register(tmpDir); err == nil {
		t.Fatal("Register(dir) expected error, got nil")
	}
	if _, err := proxy.Register(filepath.Join(tmpDir, "missing.mp4")); err == nil {
		t.Fatal("Register(missing) expected error, got nil")
	}

	mediaURL, err := proxy.Register(videoPath)
	if err != nil {
		t.Fatalf("Register(videoPath) error = %v", err)
	}
	if !strings.HasPrefix(mediaURL, "http://127.0.0.1:") || !strings.Contains(mediaURL, "/media/") {
		t.Fatalf("unexpected media URL: %s", mediaURL)
	}

	// Re-registering same file returns same token URL.
	mediaURL2, err := proxy.Register(videoPath)
	if err != nil {
		t.Fatalf("Register(videoPath) second call error = %v", err)
	}
	if mediaURL2 != mediaURL {
		t.Fatalf("expected idempotent URL %q, got %q", mediaURL, mediaURL2)
	}

	// Request first 1024 bytes via Range header.
	req, err := http.NewRequest(http.MethodGet, mediaURL, nil)
	if err != nil {
		t.Fatalf("NewRequest() error = %v", err)
	}
	req.Header.Set("Range", "bytes=0-1023")

	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("Do(Range 0-1023) error = %v", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusPartialContent {
		t.Fatalf("expected status 206, got %d", resp.StatusCode)
	}
	if got := resp.Header.Get("Content-Range"); got != "bytes 0-1023/4096" {
		t.Fatalf("unexpected Content-Range: %q", got)
	}

	body, err := io.ReadAll(resp.Body)
	if err != nil {
		t.Fatalf("ReadAll() error = %v", err)
	}
	if !bytes.Equal(body, payload[:1024]) {
		t.Fatalf("range body mismatch: got %d bytes", len(body))
	}

	// Unregistered token must return 404.
	badResp, err := http.Get(proxy.BaseURL() + "/media/unregistered-token-123")
	if err != nil {
		t.Fatalf("Get(unregistered) error = %v", err)
	}
	defer badResp.Body.Close()
	if badResp.StatusCode != http.StatusNotFound {
		t.Fatalf("expected 404 for unregistered token, got %d", badResp.StatusCode)
	}
}
