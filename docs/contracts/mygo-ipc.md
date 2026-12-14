# Pacific MyGo Desktop IPC Contract (`apps/desktop-mygo` <-> `apps/web`)

## Go `DesktopBridge` Struct (bound via `mygo.Bind`)

```go
type PickedVideo struct {
    Path     string `json:"path"`
    FileName string `json:"fileName"`
    Size     int64  `json:"size"`
}

type BackendStatus struct {
    Running bool   `json:"running"`
    BaseUrl string `json:"baseUrl"`
    Message string `json:"message"`
}

type AppInfo struct {
    Name    string `json:"name"`
    Version string `json:"version"`
    Runtime string `json:"runtime"` // "mygo"
}
```

### Bound Methods
1. `PickLocalVideos() ([]PickedVideo, error)` — Opens native OS multi-file picker filtered to `.mp4,.mkv,.mov,.webm,.flv`.
2. `GetLocalMediaUrl(filePath string) (string, error)` — Registers file in token-gated `127.0.0.1` Range proxy and returns `http://127.0.0.1:<proxyPort>/media/<token>`.
3. `GetBackendStatus() BackendStatus` — Returns current Python sidecar health & URL (`http://127.0.0.1:8000`).
4. `OpenPath(targetPath string) error` — Reveals exported file or folder in OS file manager.
5. `GetAppInfo() AppInfo` — Returns app metadata.

### Events (`mygo.NewEvent`)
- `backend-status`: `BackendStatus` payload pushed whenever sidecar transitions state.

## Frontend `apps/web/src/lib/bridge.ts`
- Detects MyGo runtime (`window.mygo` or generated client); falls back cleanly to browser Web mode (`isDesktop: false`), where local video import submits a local path or file upload and playback uses `/api/media/{id}/stream`.
