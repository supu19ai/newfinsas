"use client";

import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}
interface State {
  error: Error | null;
}

export default class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("[ErrorBoundary]", error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      if (this.props.fallback) return this.props.fallback;
      return (
        <div style={{
          flex: 1,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          padding: 24,
          gap: 8,
          color: "#9E9E9E",
          fontFamily: "Inter, sans-serif",
        }}>
          <div style={{ fontSize: 13, color: "#C62828", fontWeight: 500 }}>Component error</div>
          <div style={{ fontSize: 11, fontFamily: "Roboto Mono, monospace", color: "#9E9E9E", maxWidth: 480, textAlign: "center" }}>
            {this.state.error.message}
          </div>
          <button
            onClick={() => this.setState({ error: null })}
            style={{
              marginTop: 8,
              height: 24,
              padding: "0 12px",
              fontSize: 11,
              fontFamily: "Inter, sans-serif",
              borderRadius: 3,
              border: "1px solid #262632",
              cursor: "pointer",
              background: "transparent",
              color: "#9E9E9E",
            }}
          >
            Retry
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
