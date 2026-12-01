"use client";

import { useStore } from "@/lib/store";
import { MODULE_DEFS } from "./IconRail";

export default function MainViewport({ children }: { children: React.ReactNode }) {
  const { currentModule, currentSubModule } = useStore();
  const mod = MODULE_DEFS.find((m) => m.id === currentModule);
  const sub = mod?.subModules.find((s) => s.id === currentSubModule);

  return (
    <div className="flex flex-col flex-1 overflow-hidden" style={{ background: "#121216" }}>
      {/* Breadcrumb */}
      <div
        style={{
          height: 24,
          display: "flex",
          alignItems: "center",
          paddingLeft: 12,
          borderBottom: "1px solid #262632",
          fontFamily: "Inter, sans-serif",
          fontSize: 11,
          color: "#9E9E9E",
          gap: 6,
          flexShrink: 0,
        }}
      >
        <span style={{ color: "#cccccc" }}>{mod?.label ?? ""}</span>
        {sub && (
          <>
            <span>&rsaquo;</span>
            <span>{sub.label}</span>
          </>
        )}
      </div>
      {/* Content */}
      <div className="flex flex-1 overflow-hidden">{children}</div>
    </div>
  );
}
