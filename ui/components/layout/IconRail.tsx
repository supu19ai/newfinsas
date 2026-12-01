"use client";

import { BarChart2, Server, Shield, Zap } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { type Module, useStore } from "@/lib/store";
import FlyoutNav from "./FlyoutNav";

export interface SubModule {
  id: string;
  label: string;
}

export interface ModuleDef {
  id: Module;
  icon: React.ReactNode;
  label: string;
  subModules: SubModule[];
}

export const MODULE_DEFS: ModuleDef[] = [
  {
    id: "module1",
    icon: <BarChart2 size={20} />,
    label: "Data Observatory",
    subModules: [
      { id: "chart", label: "Chart View" },
      { id: "indicators", label: "Indicators Table" },
      { id: "macro", label: "Macro / Regime" },
      { id: "data", label: "Data Retrieval" },
    ],
  },
  {
    id: "module2",
    icon: <Zap size={20} />,
    label: "Alpha Factory",
    subModules: [
      { id: "strategies", label: "Strategy Catalog" },
      { id: "backtest", label: "Backtest Results" },
      { id: "signals", label: "Alpha Signals" },
      { id: "sandbox", label: "Code Sandbox" },
    ],
  },
  {
    id: "module3",
    icon: <Shield size={20} />,
    label: "Execution & Risk",
    subModules: [
      { id: "positions", label: "Positions & PnL" },
      { id: "risk", label: "Risk Gate" },
      { id: "attribution", label: "Attribution" },
      { id: "rl", label: "RL Agent" },
    ],
  },
  {
    id: "module4",
    icon: <Server size={20} />,
    label: "Infra & Settings",
    subModules: [
      { id: "health", label: "Service Health" },
      { id: "registry", label: "Strategy Registry" },
      { id: "kafka", label: "Kafka Lag" },
    ],
  },
];

export default function IconRail() {
  const { currentModule, setModule } = useStore();
  const router = useRouter();
  const [openModuleId, setOpenModuleId] = useState<Module | null>(null);
  const openTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const closeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const handleMouseEnter = (modId: Module) => {
    if (closeTimerRef.current) clearTimeout(closeTimerRef.current);
    setOpenModuleId(modId);
  };

  const handleMouseLeave = () => {
    if (openTimerRef.current) clearTimeout(openTimerRef.current);
    closeTimerRef.current = setTimeout(() => setOpenModuleId(null), 300);
  };

  const handleSubModuleSelect = (mod: ModuleDef, sub: SubModule) => {
    setOpenModuleId(null);
    setModule(mod.id, sub.id);
    router.push(`/${mod.id}/${sub.id}`);
  };

  return (
    <div className="relative flex flex-col h-full" style={{ zIndex: 100, overflow: "visible" }} onMouseLeave={handleMouseLeave}>
      {/* Icon rail */}
      <div
        className="flex flex-col items-center gap-1 py-3"
        style={{ width: 48, background: "#181820", borderRight: "1px solid #262632" }}
      >
        {/* Logo */}
        <div
          className="flex items-center justify-center mb-4"
          style={{ width: 32, height: 32, fontSize: 11, fontFamily: "Roboto Mono, monospace", color: "#3D6A9E", fontWeight: 700, letterSpacing: 1 }}
        >
          FS
        </div>

        {MODULE_DEFS.map((mod) => {
          const isActive = currentModule === mod.id;
          const isOpen = openModuleId === mod.id;
          return (
            <button
              key={mod.id}
              onMouseEnter={() => handleMouseEnter(mod.id)}
              onClick={() => {
                const sub = mod.subModules[0];
                setOpenModuleId(mod.id);
                setModule(mod.id, sub.id);
                router.push(`/${mod.id}/${sub.id}`);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") setOpenModuleId(mod.id);
              }}
              title={mod.label}
              aria-label={mod.label}
              style={{
                width: 40,
                height: 40,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                borderRadius: 4,
                border: "none",
                cursor: "pointer",
                position: "relative",
                background: isActive || isOpen ? "#1B365D" : "transparent",
                color: isActive || isOpen ? "#ffffff" : "#9E9E9E",
                borderLeft: isActive ? "2px solid #3D6A9E" : "2px solid transparent",
                transition: "background 0.1s, color 0.1s",
              }}
            >
              {mod.icon}
            </button>
          );
        })}
      </div>

      {/* Flyout */}
      {openModuleId && (
        <FlyoutNav
          mod={MODULE_DEFS.find((m) => m.id === openModuleId)!}
          onSelect={handleSubModuleSelect}
          onMouseEnter={() => {
            if (closeTimerRef.current) clearTimeout(closeTimerRef.current);
          }}
          onMouseLeave={handleMouseLeave}
        />
      )}
    </div>
  );
}
