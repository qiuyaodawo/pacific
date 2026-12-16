package main

import (
	"context"
	"errors"
	"log"
	"os"
	"sync"

	"github.com/egoist/mygo"

	"pacific-desktop/internal/bridge"
	"pacific-desktop/internal/media"
	"pacific-desktop/internal/sidecar"
)

var BackendStatusEvent = mygo.NewEvent[bridge.BackendStatus]("backend-status")

func main() {
	proxy, err := media.NewProxy()
	if err != nil {
		log.Fatalf("start media proxy: %v", err)
	}
	defer func() {
		_ = proxy.Close()
	}()

	var (
		winMu     sync.RWMutex
		activeWin *mygo.Window
	)

	sidecarMgr := sidecar.NewManager(sidecar.Config{
		OnStatusChange: func(st sidecar.Status) {
			winMu.RLock()
			w := activeWin
			winMu.RUnlock()
			if w == nil {
				return
			}
			BackendStatusEvent.Emit(w, bridge.BackendStatus{
				Running: st.Running,
				BaseUrl: st.BaseURL,
				Message: st.Message,
			})
		},
	})
	defer func() {
		_ = sidecarMgr.Stop()
	}()

	desktopBridge := bridge.NewDesktopBridge(bridge.Options{
		Proxy:   proxy,
		Sidecar: sidecarMgr,
		Version: "0.1.0",
		PickFiles: func() ([]string, error) {
			winMu.RLock()
			parent := activeWin
			winMu.RUnlock()

			paths, err := mygo.Dialog.Open(mygo.OpenDialogOptions{
				Parent:   parent,
				Title:    "Select Local Videos",
				Multiple: true,
				Filters: []mygo.FileFilter{
					{
						Name:       "Video Files",
						Extensions: []string{"mp4", "mkv", "mov", "webm", "flv"},
					},
				},
			})
			if errors.Is(err, mygo.ErrCanceled) {
				return nil, nil
			}
			return paths, err
		},
		OpenPath: func(targetPath string) error {
			info, err := os.Stat(targetPath)
			if err != nil {
				return err
			}
			if info.IsDir() {
				return mygo.Shell.OpenPath(targetPath)
			}
			mygo.Shell.ShowItemInFolder(targetPath)
			return nil
		},
		Minimize: func() {
			winMu.RLock()
			w := activeWin
			winMu.RUnlock()
			if w != nil {
				w.Minimize()
			}
		},
		ToggleMaximize: func() bool {
			winMu.RLock()
			w := activeWin
			winMu.RUnlock()
			if w == nil {
				return false
			}
			if w.IsMaximized() {
				w.Unmaximize()
				return false
			}
			w.Maximize()
			return true
		},
		IsMaximized: func() bool {
			winMu.RLock()
			w := activeWin
			winMu.RUnlock()
			if w == nil {
				return false
			}
			return w.IsMaximized()
		},
		CloseWindow: func() {
			winMu.RLock()
			w := activeWin
			winMu.RUnlock()
			if w != nil {
				w.Close()
			}
		},
	})

	mygo.Bind(desktopBridge)

	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()

	mygo.App.WhenReady(func() {
		win := mygo.NewWindow(mygo.WindowOptions{
			Title:             "Pacific",
			Width:             1440,
			Height:            900,
			MinWidth:          960,
			MinHeight:         640,
			BackgroundColor:   "#FAFAFA",
			TitleBarStyle:     mygo.TitleBarHidden,
			HideWindowButtons: true,
			StateKey:          "main",
			URL:               "/",
		})

		winMu.Lock()
		activeWin = win
		winMu.Unlock()

		go func() {
			st := sidecarMgr.EnsureStarted(ctx)
			BackendStatusEvent.Emit(win, bridge.BackendStatus{
				Running: st.Running,
				BaseUrl: st.BaseURL,
				Message: st.Message,
			})
			sidecarMgr.StartMonitor(ctx)
		}()
	})

	if err := mygo.App.Run(); err != nil {
		log.Fatal(err)
	}
}
