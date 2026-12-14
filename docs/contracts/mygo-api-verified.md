# Verified `github.com/egoist/mygo v0.11.1` Go API Contract

Verified directly against `go1.27.4 windows/amd64` and `mygo init` (`v0.11.1`).

## Project Config (`mygo.config.ts`)
```ts
import { defineConfig } from "mygo-cli";

export default defineConfig({
  name: "Pacific",
  identifier: "dev.pacific.app",
  version: "0.1.0",
  devUrl: "http://localhost:5173",
  frontendDist: "../web/dist",
  bindings: "../web/src/mygo.ts",
  out: "build",
});
```

## Core Go Entry (`main.go`)
```go
package main

import (
	"log"
	"github.com/egoist/mygo"
)

var BackendStatusEvent = mygo.NewEvent[BackendStatus]("backend-status")

func main() {
	mygo.Bind(bridge)
	mygo.App.WhenReady(func() {
		win := mygo.NewWindow(mygo.WindowOptions{
			Title:           "Pacific",
			Width:           1440,
			Height:          900,
			MinWidth:        960,
			MinHeight:       640,
			BackgroundColor: "#FAFAFA",
			StateKey:        "main",
			URL:             "/",
		})
		// Emit events via BackendStatusEvent.Emit(win, status)
		_ = win
	})
	if err := mygo.App.Run(); err != nil {
		log.Fatal(err)
	}
}
```
Note: Keep Go tests in `internal/...` pure Go (`net/http`, `os/exec`, `httptest`) so `go test ./...` runs headlessly without launching a GUI window. `mygo.NewWindow` / `mygo.App` only run in `main.go`.
