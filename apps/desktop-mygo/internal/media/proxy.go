package media

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"errors"
	"fmt"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

var videoMimeTypes = map[string]string{
	".mp4":  "video/mp4",
	".mkv":  "video/x-matroska",
	".mov":  "video/quicktime",
	".webm": "video/webm",
	".flv":  "video/x-flv",
}

// Proxy serves registered local video files over 127.0.0.1 with HTTP Range support.
type Proxy struct {
	mu       sync.RWMutex
	tokens   map[string]string
	paths    map[string]string
	listener net.Listener
	server   *http.Server
	baseURL  string
}

// NewProxy starts a local token-gated HTTP Range proxy on 127.0.0.1.
func NewProxy() (*Proxy, error) {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return nil, fmt.Errorf("listen local media proxy: %w", err)
	}

	p := &Proxy{
		tokens:   make(map[string]string),
		paths:    make(map[string]string),
		listener: ln,
		baseURL:  "http://" + ln.Addr().String(),
	}

	mux := http.NewServeMux()
	mux.HandleFunc("/media/", p.handleMedia)

	p.server = &http.Server{
		Handler:           mux,
		ReadHeaderTimeout: 10 * time.Second,
	}

	go func() {
		if err := p.server.Serve(ln); err != nil && !errors.Is(err, http.ErrServerClosed) {
			// Server closed unexpectedly; nothing else to do here.
			_ = err
		}
	}()

	return p, nil
}

// BaseURL returns the proxy's base URL (e.g. http://127.0.0.1:54321).
func (p *Proxy) BaseURL() string {
	return p.baseURL
}

// Register validates that filePath is an existing regular file, registers a random
// access token, and returns the full media URL.
func (p *Proxy) Register(filePath string) (string, error) {
	if strings.TrimSpace(filePath) == "" {
		return "", errors.New("file path is required")
	}

	absPath, err := filepath.Abs(filePath)
	if err != nil {
		return "", fmt.Errorf("resolve file path: %w", err)
	}

	info, err := os.Stat(absPath)
	if err != nil {
		return "", fmt.Errorf("stat media file: %w", err)
	}
	if !info.Mode().IsRegular() {
		return "", fmt.Errorf("media path is not a regular file: %s", absPath)
	}

	p.mu.Lock()
	defer p.mu.Unlock()

	if existingToken, ok := p.paths[absPath]; ok {
		return p.baseURL + "/media/" + existingToken, nil
	}

	token, err := generateToken()
	if err != nil {
		return "", fmt.Errorf("generate media token: %w", err)
	}

	p.tokens[token] = absPath
	p.paths[absPath] = token
	return p.baseURL + "/media/" + token, nil
}

// Close shuts down the HTTP proxy server.
func (p *Proxy) Close() error {
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	return p.server.Shutdown(ctx)
}

func (p *Proxy) handleMedia(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet && r.Method != http.MethodHead {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}

	token := strings.TrimPrefix(r.URL.Path, "/media/")
	if token == "" || strings.Contains(token, "/") {
		http.NotFound(w, r)
		return
	}

	p.mu.RLock()
	filePath, ok := p.tokens[token]
	p.mu.RUnlock()
	if !ok {
		http.NotFound(w, r)
		return
	}

	f, err := os.Open(filePath)
	if err != nil {
		http.NotFound(w, r)
		return
	}
	defer f.Close()

	info, err := f.Stat()
	if err != nil || !info.Mode().IsRegular() {
		http.NotFound(w, r)
		return
	}

	ext := strings.ToLower(filepath.Ext(info.Name()))
	if mimeType, found := videoMimeTypes[ext]; found {
		w.Header().Set("Content-Type", mimeType)
	}

	http.ServeContent(w, r, info.Name(), info.ModTime(), f)
}

func generateToken() (string, error) {
	buf := make([]byte, 16)
	if _, err := rand.Read(buf); err != nil {
		return "", err
	}
	return hex.EncodeToString(buf), nil
}
