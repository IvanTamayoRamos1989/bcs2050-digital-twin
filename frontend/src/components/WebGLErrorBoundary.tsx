import React from "react";

export function detectWebGLSupport(): boolean {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return false;
  }
  try {
    const params = new URLSearchParams(window.location.search);
    if (params.get("fallback2d") === "1" || params.get("no_webgl") === "1") {
      return false;
    }
    const canvas = document.createElement("canvas");
    const gl = canvas.getContext("webgl2") || canvas.getContext("webgl") || canvas.getContext("experimental-webgl");
    return Boolean(gl);
  } catch {
    return false;
  }
}

interface Props {
  children: React.ReactNode;
  fallbackTitle?: string;
  renderFallback?: (errorMessage: string, retry: () => void) => React.ReactNode;
}

interface State {
  hasError: boolean;
  message: string;
}

export class WebGLErrorBoundary extends React.Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message || "WebGL Error" };
  }

  render() {
    if (this.state.hasError) {
      const retry = () => this.setState({ hasError: false, message: "" });
      if (this.props.renderFallback) {
        return this.props.renderFallback(this.state.message, retry);
      }
      return (
        <div className="flex h-full w-full items-center justify-center bg-[var(--hig-bg)] p-8 text-center">
          <div className="hig-glass-sidebar max-w-md rounded-[24px] p-6">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[var(--hig-amber)]">
              Graphics Engine Fallback
            </p>
            <h3 className="mt-2 text-lg font-semibold text-[var(--hig-ink)]">
              {this.props.fallbackTitle || "Resetting 3D Viewer"}
            </h3>
            <p className="mt-2 text-xs text-[var(--hig-ink-2)]">{this.state.message}</p>
            <button
              type="button"
              onClick={retry}
              className="hig-lift mt-4 rounded-full bg-[var(--hig-accent)] hover:bg-[var(--hig-accent-hover)] px-5 py-2 text-xs font-semibold text-white transition-colors cursor-pointer"
            >
              Retry 3D Viewer
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
