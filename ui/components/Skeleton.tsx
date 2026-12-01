"use client";

export function Skeleton({ width = "100%", height = 16, style }: { width?: number | string; height?: number | string; style?: React.CSSProperties }) {
  return (
    <div
      style={{
        width,
        height,
        background: "linear-gradient(90deg, #1e1e28 25%, #262632 50%, #1e1e28 75%)",
        backgroundSize: "200% 100%",
        borderRadius: 3,
        animation: "skeleton-shimmer 1.4s infinite",
        ...style,
      }}
    />
  );
}

export function SkeletonTable({ rows = 8, cols = 5 }: { rows?: number; cols?: number }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 2, padding: "8px 12px" }}>
      <style>{`@keyframes skeleton-shimmer { 0% { background-position: 200% 0 } 100% { background-position: -200% 0 } }`}</style>
      {Array.from({ length: rows }).map((_, r) => (
        <div key={r} style={{ display: "flex", gap: 8, height: 24, alignItems: "center" }}>
          {Array.from({ length: cols }).map((_, c) => (
            <Skeleton key={c} height={12} width={`${100 / cols}%`} />
          ))}
        </div>
      ))}
    </div>
  );
}

export function SkeletonCards({ count = 4 }: { count?: number }) {
  return (
    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", padding: 12 }}>
      <style>{`@keyframes skeleton-shimmer { 0% { background-position: 200% 0 } 100% { background-position: -200% 0 } }`}</style>
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} style={{ flex: 1, minWidth: 120, height: 72, background: "#181820", border: "1px solid #262632", borderRadius: 4, padding: "10px 12px", display: "flex", flexDirection: "column", gap: 8 }}>
          <Skeleton height={10} width="50%" />
          <Skeleton height={20} width="70%" />
        </div>
      ))}
    </div>
  );
}
