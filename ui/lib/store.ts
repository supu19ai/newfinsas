import { create } from "zustand";
import { persist } from "zustand/middleware";

export type Module = "module1" | "module2" | "module3" | "module4";

export interface AppStore {
  selectedUii: string | null;
  currentModule: Module;
  currentSubModule: string | null;
  setSelectedUii: (uii: string | null) => void;
  setModule: (mod: Module, subMod?: string) => void;
  setSubModule: (subMod: string) => void;
}

export const useStore = create<AppStore>()(
  persist(
    (set) => ({
      selectedUii: null,
      currentModule: "module1",
      currentSubModule: "chart",
      setSelectedUii: (uii) => set({ selectedUii: uii }),
      setModule: (mod, subMod) =>
        set({ currentModule: mod, currentSubModule: subMod ?? null }),
      setSubModule: (subMod) => set({ currentSubModule: subMod }),
    }),
    { name: "finsa-ui-state" }
  )
);
