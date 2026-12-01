"use client";

import { useStore } from "@/lib/store";
import type { ModuleDef, SubModule } from "./IconRail";

interface Props {
  mod: ModuleDef;
  onSelect: (mod: ModuleDef, sub: SubModule) => void;
  onMouseEnter: () => void;
  onMouseLeave: () => void;
}

export default function FlyoutNav({ mod, onSelect, onMouseEnter, onMouseLeave }: Props) {
  const { currentSubModule } = useStore();

  return (
    <div
      onMouseEnter={onMouseEnter}
      onMouseLeave={onMouseLeave}
      style={{
        position: "absolute",
        top: 0,
        left: 48,
        width: 220,
        background: "#181820",
        borderRight: "1px solid #262632",
        borderBottom: "1px solid #262632",
        zIndex: 200,
        paddingBottom: 8,
      }}
    >
      {/* Module header */}
      <div
        style={{
          padding: "12px 16px 8px",
          fontFamily: "Inter, sans-serif",
          fontSize: 10,
          fontWeight: 600,
          letterSpacing: "0.08em",
          textTransform: "uppercase",
          color: "#9E9E9E",
          borderBottom: "1px solid #262632",
          marginBottom: 4,
        }}
      >
        {mod.label}
      </div>

      {/* Sub-module list */}
      {mod.subModules.map((sub) => {
        const isActive = currentSubModule === sub.id;
        return (
          <button
            key={sub.id}
            onClick={() => onSelect(mod, sub)}
            style={{
              width: "100%",
              height: 32,
              display: "flex",
              alignItems: "center",
              paddingLeft: 16,
              paddingRight: 16,
              border: "none",
              cursor: "pointer",
              background: isActive ? "#1B365D" : "transparent",
              color: isActive ? "#ffffff" : "#cccccc",
              fontFamily: "Inter, sans-serif",
              fontSize: 11,
              textAlign: "left",
              transition: "background 0.1s",
            }}
            onMouseEnter={(e) => {
              if (!isActive) (e.currentTarget as HTMLButtonElement).style.background = "#23232e";
            }}
            onMouseLeave={(e) => {
              if (!isActive) (e.currentTarget as HTMLButtonElement).style.background = "transparent";
            }}
          >
            {sub.label}
          </button>
        );
      })}
    </div>
  );
}
