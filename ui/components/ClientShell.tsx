"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import IconRail, { MODULE_DEFS } from "@/components/layout/IconRail";
import MainViewport from "@/components/layout/MainViewport";
import Providers from "@/components/Providers";
import { useStore } from "@/lib/store";

function KeyboardShortcuts() {
  const router = useRouter();
  const { setModule } = useStore();

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (!e.altKey) return;
      const idx = ["1", "2", "3", "4"].indexOf(e.key);
      if (idx === -1) return;
      e.preventDefault();
      const mod = MODULE_DEFS[idx];
      if (!mod) return;
      const sub = mod.subModules[0];
      setModule(mod.id, sub.id);
      router.push(`/${mod.id}/${sub.id}`);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [router, setModule]);

  return null;
}

export default function ClientShell({ children }: { children: React.ReactNode }) {
  return (
    <Providers>
      <KeyboardShortcuts />
      <div style={{ display: "flex", width: "100%", height: "100%" }}>
        <IconRail />
        <MainViewport>{children}</MainViewport>
      </div>
    </Providers>
  );
}
