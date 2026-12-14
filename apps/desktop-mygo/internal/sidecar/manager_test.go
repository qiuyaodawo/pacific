package sidecar

import (
	"context"
	"net/http"
	"net/http/httptest"
	"os/exec"
	"sync/atomic"
	"testing"
	"time"
)

func TestManagerProbeAndEnsureStarted(t *testing.T) {
	var healthy atomic.Bool
	healthy.Store(true)

	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/health" {
			http.NotFound(w, r)
			return
		}
		if healthy.Load() {
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write([]byte(`{"status":"ok"}`))
			return
		}
		w.WriteHeader(http.StatusServiceUnavailable)
	}))
	defer srv.Close()

	var statusChanges atomic.Int32
	mgr := NewManager(Config{
		BaseURL:      srv.URL,
		HealthPath:   "/api/health",
		ProbeTimeout: 500 * time.Millisecond,
		OnStatusChange: func(st Status) {
			statusChanges.Add(1)
		},
	})
	defer func() {
		if err := mgr.Stop(); err != nil {
			t.Errorf("Stop() error = %v", err)
		}
	}()

	ctx := context.Background()
	if !mgr.Probe(ctx) {
		t.Fatal("expected Probe() to return true for healthy server")
	}

	st := mgr.EnsureStarted(ctx)
	if !st.Running || st.BaseURL != srv.URL {
		t.Fatalf("unexpected EnsureStarted status: %+v", st)
	}
	if statusChanges.Load() == 0 {
		t.Fatal("expected OnStatusChange callback to fire")
	}

	healthy.Store(false)
	if mgr.Probe(ctx) {
		t.Fatal("expected Probe() to return false for 503 server")
	}
}

func TestManagerEnsureStartedFailsGracefullyWhenCommandMissing(t *testing.T) {
	srv := httptest.NewServer(http.NotFoundHandler())
	srvURL := srv.URL
	srv.Close() // Closed so Probe fails immediately.

	mgr := NewManager(Config{
		BaseURL:      srvURL,
		HealthPath:   "/api/health",
		ProbeTimeout: 200 * time.Millisecond,
		CommandFactory: func(workDir string) *exec.Cmd {
			return exec.Command("nonexistent-binary-for-pacific-test")
		},
	})
	defer func() {
		_ = mgr.Stop()
	}()

	st := mgr.EnsureStarted(context.Background())
	if st.Running {
		t.Fatalf("expected Running=false when sidecar binary is missing, got %+v", st)
	}
	if st.Message == "" {
		t.Fatal("expected error message when sidecar binary is missing")
	}
}
