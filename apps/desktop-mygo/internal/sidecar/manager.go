package sidecar

import (
	"context"
	"fmt"
	"net/http"
	"os/exec"
	"runtime"
	"strconv"
	"sync"
	"time"
)

const (
	DefaultBaseURL      = "http://127.0.0.1:8000"
	DefaultHealthPath   = "/api/health"
	DefaultWorkDir      = "../../backend"
	DefaultProbeTimeout = 1500 * time.Millisecond
	DefaultPollInterval = 3 * time.Second
)

// Status represents the Python backend sidecar's current health and endpoint.
type Status struct {
	Running bool
	BaseURL string
	Message string
}

// Config configures the sidecar Manager.
type Config struct {
	BaseURL        string
	HealthPath     string
	WorkDir        string
	ProbeTimeout   time.Duration
	PollInterval   time.Duration
	OnStatusChange func(Status)
	CommandFactory func(workDir string) *exec.Cmd
}

// Manager probes, starts, monitors, and stops the Python FastAPI sidecar.
type Manager struct {
	cfg    Config
	client *http.Client

	mu          sync.Mutex
	cmd         *exec.Cmd
	startedByUs bool
	status      Status
	stopOnce    sync.Once
	stopCh      chan struct{}
}

// NewManager creates a sidecar Manager with sensible defaults.
func NewManager(cfg Config) *Manager {
	if cfg.BaseURL == "" {
		cfg.BaseURL = DefaultBaseURL
	}
	if cfg.HealthPath == "" {
		cfg.HealthPath = DefaultHealthPath
	}
	if cfg.WorkDir == "" {
		cfg.WorkDir = DefaultWorkDir
	}
	if cfg.ProbeTimeout <= 0 {
		cfg.ProbeTimeout = DefaultProbeTimeout
	}
	if cfg.PollInterval <= 0 {
		cfg.PollInterval = DefaultPollInterval
	}
	if cfg.CommandFactory == nil {
		cfg.CommandFactory = defaultCommandFactory
	}

	return &Manager{
		cfg: cfg,
		client: &http.Client{
			Timeout: cfg.ProbeTimeout,
		},
		status: Status{
			Running: false,
			BaseURL: cfg.BaseURL,
			Message: "Checking backend...",
		},
		stopCh: make(chan struct{}),
	}
}

func defaultCommandFactory(workDir string) *exec.Cmd {
	cmd := exec.Command("uv", "run", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000")
	cmd.Dir = workDir
	return cmd
}

// Probe checks whether the backend health endpoint responds with 2xx.
func (m *Manager) Probe(ctx context.Context) bool {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, m.cfg.BaseURL+m.cfg.HealthPath, nil)
	if err != nil {
		return false
	}
	resp, err := m.client.Do(req)
	if err != nil {
		return false
	}
	defer resp.Body.Close()
	return resp.StatusCode >= 200 && resp.StatusCode < 300
}

// Status returns the last known backend status.
func (m *Manager) Status() Status {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.status
}

// EnsureStarted probes the backend and spawns the sidecar if it is not already running.
func (m *Manager) EnsureStarted(ctx context.Context) Status {
	if m.Probe(ctx) {
		return m.setStatus(Status{
			Running: true,
			BaseURL: m.cfg.BaseURL,
			Message: "Backend ready",
		})
	}

	m.mu.Lock()
	alreadyRunning := m.cmd != nil && m.cmd.Process != nil
	m.mu.Unlock()

	if !alreadyRunning {
		cmd := m.cfg.CommandFactory(m.cfg.WorkDir)
		if err := cmd.Start(); err != nil {
			return m.setStatus(Status{
				Running: false,
				BaseURL: m.cfg.BaseURL,
				Message: fmt.Sprintf("Failed to start backend: %v", err),
			})
		}

		m.mu.Lock()
		m.cmd = cmd
		m.startedByUs = true
		m.mu.Unlock()

		go m.waitForExit(cmd)
	}

	m.setStatus(Status{
		Running: false,
		BaseURL: m.cfg.BaseURL,
		Message: "Starting backend sidecar...",
	})

	// Wait briefly for the sidecar to become healthy.
	deadline := time.NewTimer(5 * time.Second)
	defer deadline.Stop()
	ticker := time.NewTicker(250 * time.Millisecond)
	defer ticker.Stop()

	for {
		if m.Probe(ctx) {
			return m.setStatus(Status{
				Running: true,
				BaseURL: m.cfg.BaseURL,
				Message: "Backend ready",
			})
		}

		select {
		case <-ctx.Done():
			return m.Status()
		case <-m.stopCh:
			return m.Status()
		case <-deadline.C:
			return m.Status()
		case <-ticker.C:
		}
	}
}

// StartMonitor periodically probes the backend until ctx is canceled or Stop is called.
func (m *Manager) StartMonitor(ctx context.Context) {
	ticker := time.NewTicker(m.cfg.PollInterval)
	defer ticker.Stop()

	for {
		select {
		case <-ctx.Done():
			return
		case <-m.stopCh:
			return
		case <-ticker.C:
			if m.Probe(ctx) {
				m.setStatus(Status{
					Running: true,
					BaseURL: m.cfg.BaseURL,
					Message: "Backend ready",
				})
			} else {
				m.setStatus(Status{
					Running: false,
					BaseURL: m.cfg.BaseURL,
					Message: "Backend unreachable",
				})
			}
		}
	}
}

// Stop stops monitoring and terminates the sidecar process if it was started by this Manager.
func (m *Manager) Stop() error {
	m.stopOnce.Do(func() {
		close(m.stopCh)
	})

	m.mu.Lock()
	cmd := m.cmd
	startedByUs := m.startedByUs
	m.cmd = nil
	m.startedByUs = false
	m.mu.Unlock()

	if !startedByUs || cmd == nil || cmd.Process == nil {
		return nil
	}

	err := terminateProcessTree(cmd)
	m.setStatus(Status{
		Running: false,
		BaseURL: m.cfg.BaseURL,
		Message: "Backend stopped",
	})
	return err
}

func (m *Manager) waitForExit(cmd *exec.Cmd) {
	_ = cmd.Wait()
	m.mu.Lock()
	if m.cmd == cmd {
		m.cmd = nil
		m.startedByUs = false
	}
	m.mu.Unlock()
}

func (m *Manager) setStatus(next Status) Status {
	m.mu.Lock()
	changed := m.status != next
	m.status = next
	cb := m.cfg.OnStatusChange
	m.mu.Unlock()

	if changed && cb != nil {
		cb(next)
	}
	return next
}

func terminateProcessTree(cmd *exec.Cmd) error {
	if cmd.Process == nil {
		return nil
	}
	if runtime.GOOS == "windows" {
		killCmd := exec.Command("taskkill", "/F", "/T", "/PID", strconv.Itoa(cmd.Process.Pid))
		if err := killCmd.Run(); err == nil {
			return nil
		}
	}
	return cmd.Process.Kill()
}
