package bridge

import (
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"

	"pacific-desktop/internal/media"
	"pacific-desktop/internal/sidecar"
)

// PickedVideo describes a local video file selected via the native OS file picker.
type PickedVideo struct {
	Path     string `json:"path"`
	FileName string `json:"fileName"`
	Size     int64  `json:"size"`
}

// BackendStatus describes the Python FastAPI sidecar health and base URL.
type BackendStatus struct {
	Running bool   `json:"running"`
	BaseUrl string `json:"baseUrl"`
	Message string `json:"message"`
}

// AppInfo describes the Pacific desktop runtime metadata.
type AppInfo struct {
	Name    string `json:"name"`
	Version string `json:"version"`
	Runtime string `json:"runtime"`
}

// DesktopBridge exposes desktop capabilities to the frontend via mygo.Bind.
type DesktopBridge struct {
	proxy          *media.Proxy
	sidecar        *sidecar.Manager
	pickFiles      func() ([]string, error)
	openPath       func(targetPath string) error
	minimize       func()
	toggleMaximize func() bool
	isMaximized    func() bool
	closeWindow    func()
	appInfo        AppInfo
}

// Options configures a DesktopBridge instance.
type Options struct {
	Proxy          *media.Proxy
	Sidecar        *sidecar.Manager
	PickFiles      func() ([]string, error)
	OpenPath       func(targetPath string) error
	Minimize       func()
	ToggleMaximize func() bool
	IsMaximized    func() bool
	CloseWindow    func()
	Version        string
}

// NewDesktopBridge constructs a DesktopBridge wired to the media proxy and sidecar manager.
func NewDesktopBridge(opts Options) *DesktopBridge {
	version := opts.Version
	if version == "" {
		version = "0.1.0"
	}
	return &DesktopBridge{
		proxy:          opts.Proxy,
		sidecar:        opts.Sidecar,
		pickFiles:      opts.PickFiles,
		openPath:       opts.OpenPath,
		minimize:       opts.Minimize,
		toggleMaximize: opts.ToggleMaximize,
		isMaximized:    opts.IsMaximized,
		closeWindow:    opts.CloseWindow,
		appInfo: AppInfo{
			Name:    "Pacific",
			Version: version,
			Runtime: "mygo",
		},
	}
}

// PickLocalVideos opens the native OS multi-file picker filtered to supported video formats.
func (b *DesktopBridge) PickLocalVideos() ([]PickedVideo, error) {
	if b.pickFiles == nil {
		return nil, errors.New("native file picker is not configured")
	}

	paths, err := b.pickFiles()
	if err != nil {
		return nil, err
	}
	if len(paths) == 0 {
		return []PickedVideo{}, nil
	}

	videos := make([]PickedVideo, 0, len(paths))
	for _, p := range paths {
		if strings.TrimSpace(p) == "" {
			continue
		}
		absPath, err := filepath.Abs(p)
		if err != nil {
			return nil, fmt.Errorf("resolve picked file path: %w", err)
		}
		info, err := os.Stat(absPath)
		if err != nil {
			return nil, fmt.Errorf("stat picked file: %w", err)
		}
		if !info.Mode().IsRegular() {
			continue
		}
		videos = append(videos, PickedVideo{
			Path:     absPath,
			FileName: filepath.Base(absPath),
			Size:     info.Size(),
		})
	}
	return videos, nil
}

// GetLocalMediaUrl registers filePath in the 127.0.0.1 Range proxy and returns its URL.
func (b *DesktopBridge) GetLocalMediaUrl(filePath string) (string, error) {
	if b.proxy == nil {
		return "", errors.New("media proxy is not initialized")
	}
	return b.proxy.Register(filePath)
}

// GetBackendStatus returns the current Python sidecar health and base URL.
func (b *DesktopBridge) GetBackendStatus() BackendStatus {
	if b.sidecar == nil {
		return BackendStatus{
			Running: false,
			BaseUrl: sidecar.DefaultBaseURL,
			Message: "Sidecar manager not initialized",
		}
	}
	st := b.sidecar.Status()
	return BackendStatus{
		Running: st.Running,
		BaseUrl: st.BaseURL,
		Message: st.Message,
	}
}

// OpenPath reveals an exported file or opens a folder in the OS file manager.
func (b *DesktopBridge) OpenPath(targetPath string) error {
	if strings.TrimSpace(targetPath) == "" {
		return errors.New("target path is required")
	}
	absPath, err := filepath.Abs(targetPath)
	if err != nil {
		return fmt.Errorf("resolve target path: %w", err)
	}
	if _, err := os.Stat(absPath); err != nil {
		return fmt.Errorf("stat target path: %w", err)
	}

	if b.openPath != nil {
		return b.openPath(absPath)
	}
	return defaultOpenPath(absPath)
}

// GetAppInfo returns Pacific desktop runtime metadata.
func (b *DesktopBridge) GetAppInfo() AppInfo {
	return b.appInfo
}

// Minimize minimizes the main desktop window.
func (b *DesktopBridge) Minimize() {
	if b.minimize != nil {
		b.minimize()
	}
}

// ToggleMaximize toggles between maximized and restored window states and returns the new state.
func (b *DesktopBridge) ToggleMaximize() bool {
	if b.toggleMaximize != nil {
		return b.toggleMaximize()
	}
	return false
}

// IsMaximized reports whether the main desktop window is currently maximized.
func (b *DesktopBridge) IsMaximized() bool {
	if b.isMaximized != nil {
		return b.isMaximized()
	}
	return false
}

// CloseWindow closes the main desktop window.
func (b *DesktopBridge) CloseWindow() {
	if b.closeWindow != nil {
		b.closeWindow()
	}
}

func defaultOpenPath(absPath string) error {
	info, err := os.Stat(absPath)
	if err != nil {
		return err
	}

	switch runtime.GOOS {
	case "windows":
		if info.IsDir() {
			return exec.Command("explorer.exe", absPath).Start()
		}
		return exec.Command("explorer.exe", "/select,"+absPath).Start()
	case "darwin":
		if info.IsDir() {
			return exec.Command("open", absPath).Start()
		}
		return exec.Command("open", "-R", absPath).Start()
	default:
		target := absPath
		if !info.IsDir() {
			target = filepath.Dir(absPath)
		}
		return exec.Command("xdg-open", target).Start()
	}
}
