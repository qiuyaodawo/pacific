export interface PickedVideo {
  path: string;
  fileName: string;
  size: number;
}

export interface BackendStatus {
  running: boolean;
  baseUrl: string;
  message: string;
}

export interface AppInfo {
  name: string;
  version: string;
  runtime: "mygo" | "web";
}

interface MyGoDesktopBridge {
  PickLocalVideos?: () => Promise<PickedVideo[]>;
  GetLocalMediaUrl?: (filePath: string) => Promise<string>;
  GetBackendStatus?: () => Promise<BackendStatus>;
  OpenPath?: (targetPath: string) => Promise<void>;
  GetAppInfo?: () => Promise<AppInfo>;
  Minimize?: () => Promise<void>;
  ToggleMaximize?: () => Promise<boolean>;
  IsMaximized?: () => Promise<boolean>;
  CloseWindow?: () => Promise<void>;
  EventsOn?: (event: string, callback: (payload: unknown) => void) => () => void;
}

interface MyGoWindow extends Window {
  mygo?: {
    DesktopBridge?: MyGoDesktopBridge;
    call?: (method: string, ...args: unknown[]) => Promise<unknown>;
    on?: (event: string, callback: (payload: unknown) => void) => () => void;
    Desktop?: MyGoDesktopBridge;
  };
  DesktopBridge?: MyGoDesktopBridge;
}

function getMyGoBridge(): MyGoDesktopBridge | null {
  if (typeof window === "undefined") {
    return null;
  }
  const win = window as MyGoWindow;
  if (win.DesktopBridge) {
    return win.DesktopBridge;
  }
  if (win.mygo?.DesktopBridge) {
    return win.mygo.DesktopBridge;
  }
  if (win.mygo?.Desktop) {
    return win.mygo.Desktop;
  }
  return null;
}

function hasMyGoCall(): boolean {
  if (typeof window === "undefined") {
    return false;
  }
  const win = window as MyGoWindow;
  return typeof win.mygo?.call === "function";
}

export const desktopBridge = {
  get isDesktop(): boolean {
    return getMyGoBridge() !== null || hasMyGoCall();
  },

  async pickLocalVideos(): Promise<PickedVideo[]> {
    const bridge = getMyGoBridge();
    if (bridge?.PickLocalVideos) {
      return bridge.PickLocalVideos();
    }
    const win = window as MyGoWindow;
    if (win.mygo?.call) {
      const res = await win.mygo.call("DesktopBridge.PickLocalVideos");
      return Array.isArray(res) ? (res as PickedVideo[]) : [];
    }
    return [];
  },

  async getLocalMediaUrl(filePath: string): Promise<string | null> {
    const bridge = getMyGoBridge();
    if (bridge?.GetLocalMediaUrl) {
      return bridge.GetLocalMediaUrl(filePath);
    }
    const win = window as MyGoWindow;
    if (win.mygo?.call) {
      const res = await win.mygo.call("DesktopBridge.GetLocalMediaUrl", filePath);
      return typeof res === "string" ? res : null;
    }
    return null;
  },

  async getBackendStatus(): Promise<BackendStatus> {
    const bridge = getMyGoBridge();
    if (bridge?.GetBackendStatus) {
      return bridge.GetBackendStatus();
    }
    const win = window as MyGoWindow;
    if (win.mygo?.call) {
      const res = await win.mygo.call("DesktopBridge.GetBackendStatus");
      if (res && typeof res === "object") {
        return res as BackendStatus;
      }
    }
    return {
      running: true,
      baseUrl: "",
      message: "Web mode (proxied to /api)",
    };
  },

  async openPath(targetPath: string): Promise<void> {
    const bridge = getMyGoBridge();
    if (bridge?.OpenPath) {
      await bridge.OpenPath(targetPath);
      return;
    }
    const win = window as MyGoWindow;
    if (win.mygo?.call) {
      await win.mygo.call("DesktopBridge.OpenPath", targetPath);
    }
  },

  async getAppInfo(): Promise<AppInfo> {
    const bridge = getMyGoBridge();
    if (bridge?.GetAppInfo) {
      return bridge.GetAppInfo();
    }
    const win = window as MyGoWindow;
    if (win.mygo?.call) {
      const res = await win.mygo.call("DesktopBridge.GetAppInfo");
      if (res && typeof res === "object") {
        return res as AppInfo;
      }
    }
    return {
      name: "Pacific",
      version: "0.1.0",
      runtime: "web",
    };
  },

  async minimizeWindow(): Promise<void> {
    const bridge = getMyGoBridge();
    if (bridge?.Minimize) {
      await bridge.Minimize();
      return;
    }
    const win = window as MyGoWindow;
    if (win.mygo?.call) {
      await win.mygo.call("DesktopBridge.Minimize");
    }
  },

  async toggleMaximizeWindow(): Promise<boolean> {
    const bridge = getMyGoBridge();
    if (bridge?.ToggleMaximize) {
      return bridge.ToggleMaximize();
    }
    const win = window as MyGoWindow;
    if (win.mygo?.call) {
      const res = await win.mygo.call("DesktopBridge.ToggleMaximize");
      return Boolean(res);
    }
    return false;
  },

  async isWindowMaximized(): Promise<boolean> {
    const bridge = getMyGoBridge();
    if (bridge?.IsMaximized) {
      return bridge.IsMaximized();
    }
    const win = window as MyGoWindow;
    if (win.mygo?.call) {
      const res = await win.mygo.call("DesktopBridge.IsMaximized");
      return Boolean(res);
    }
    return false;
  },

  async closeWindow(): Promise<void> {
    const bridge = getMyGoBridge();
    if (bridge?.CloseWindow) {
      await bridge.CloseWindow();
      return;
    }
    const win = window as MyGoWindow;
    if (win.mygo?.call) {
      await win.mygo.call("DesktopBridge.CloseWindow");
    }
  },

  subscribeBackendStatus(callback: (status: BackendStatus) => void): () => void {
    const bridge = getMyGoBridge();
    if (bridge?.EventsOn) {
      return bridge.EventsOn("backend-status", (payload) => {
        if (payload && typeof payload === "object") {
          callback(payload as BackendStatus);
        }
      });
    }
    const win = window as MyGoWindow;
    if (win.mygo?.on) {
      return win.mygo.on("backend-status", (payload) => {
        if (payload && typeof payload === "object") {
          callback(payload as BackendStatus);
        }
      });
    }
    return () => {};
  },
};
