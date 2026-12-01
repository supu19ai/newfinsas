"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { type Asset, fetchAssets } from "@/lib/api";
import { useStore } from "@/lib/store";

const CLASS_COLORS: Record<string, string> = {
  EQ: "#3D6A9E",
  IX: "#C47D1E",
  FI: "#5C8A5E",
  FX: "#9C7A3A",
  CM: "#8A5C8A",
  CR: "#6A8A9C",
  FU: "#9C5C5C",
};

function countryFromUii(uii: string): string {
  return uii.split(".")[1] ?? "??";
}

export default function AssetRail() {
  const { selectedUii, setSelectedUii } = useStore();
  const [search, setSearch] = useState("");
  const [classFilter, setClassFilter] = useState<string | null>(null);
  const [countryFilter, setCountryFilter] = useState<string | null>(null);

  const { data: assets = [], isLoading, isError } = useQuery({
    queryKey: ["assets"],
    queryFn: fetchAssets,
  });

  const assetClasses = useMemo(
    () => Array.from(new Set(assets.map((a) => a.asset_class))).sort(),
    [assets]
  );

  const countries = useMemo(
    () => Array.from(new Set(assets.map((a) => countryFromUii(a.uii)))).sort(),
    [assets]
  );

  const filtered = useMemo(() => {
    const q = search.toLowerCase();
    return assets.filter((a) => {
      const matchSearch = !q || a.uii.toLowerCase().includes(q) || a.name.toLowerCase().includes(q);
      const matchClass = !classFilter || a.asset_class === classFilter;
      const matchCountry = !countryFilter || countryFromUii(a.uii) === countryFilter;
      return matchSearch && matchClass && matchCountry;
    });
  }, [assets, search, classFilter, countryFilter]);

  return (
    <div
      style={{
        width: 220,
        flexShrink: 0,
        display: "flex",
        flexDirection: "column",
        background: "#181820",
        borderRight: "1px solid #262632",
        height: "100%",
      }}
    >
      {/* Search */}
      <div style={{ padding: "8px 8px 4px" }}>
        <input
          type="text"
          placeholder="Search UII / name…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          style={{
            width: "100%",
            height: 28,
            background: "#121216",
            border: "1px solid #262632",
            borderRadius: 3,
            color: "#e0e0e0",
            fontFamily: "Inter, sans-serif",
            fontSize: 11,
            padding: "0 8px",
            outline: "none",
          }}
        />
      </div>

      {/* Asset-class filter chips */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: 4,
          padding: "4px 8px",
          borderBottom: "1px solid #262632",
        }}
      >
        {assetClasses.map((cls) => {
          const active = classFilter === cls;
          return (
            <button
              key={cls}
              onClick={() => setClassFilter(active ? null : cls)}
              style={{
                height: 18,
                padding: "0 6px",
                borderRadius: 2,
                border: "none",
                cursor: "pointer",
                fontFamily: "Inter, sans-serif",
                fontSize: 10,
                fontWeight: 600,
                background: active ? CLASS_COLORS[cls] ?? "#3D6A9E" : "#262632",
                color: active ? "#ffffff" : "#9E9E9E",
              }}
            >
              {cls}
            </button>
          );
        })}
      </div>

      {/* Country filter chips */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: 4,
          padding: "4px 8px",
          borderBottom: "1px solid #262632",
        }}
      >
        {countries.map((cc) => {
          const active = countryFilter === cc;
          return (
            <button
              key={cc}
              onClick={() => setCountryFilter(active ? null : cc)}
              style={{
                height: 18,
                padding: "0 6px",
                borderRadius: 2,
                border: "none",
                cursor: "pointer",
                fontFamily: "Roboto Mono, monospace",
                fontSize: 10,
                background: active ? "#1B365D" : "#262632",
                color: active ? "#ffffff" : "#9E9E9E",
              }}
            >
              {cc}
            </button>
          );
        })}
      </div>

      {/* Results count */}
      <div
        style={{
          padding: "4px 8px",
          fontFamily: "Inter, sans-serif",
          fontSize: 10,
          color: "#9E9E9E",
        }}
      >
        {isLoading ? "Loading…" : isError ? "Error loading assets" : `${filtered.length} instruments`}
      </div>

      {/* Instrument list */}
      <div style={{ flex: 1, overflowY: "auto" }}>
        {filtered.map((asset) => {
          const isSelected = selectedUii === asset.uii;
          const cls = asset.asset_class;
          const dot = CLASS_COLORS[cls] ?? "#9E9E9E";
          return (
            <button
              key={asset.uii}
              onClick={() => setSelectedUii(asset.uii)}
              style={{
                width: "100%",
                display: "flex",
                flexDirection: "column",
                padding: "5px 8px",
                border: "none",
                borderBottom: "1px solid #262632",
                cursor: "pointer",
                background: isSelected ? "#1B365D" : "transparent",
                textAlign: "left",
              }}
              onMouseEnter={(e) => {
                if (!isSelected) (e.currentTarget as HTMLButtonElement).style.background = "#23232e";
              }}
              onMouseLeave={(e) => {
                if (!isSelected) (e.currentTarget as HTMLButtonElement).style.background = "transparent";
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
                <span
                  style={{
                    width: 6,
                    height: 6,
                    borderRadius: "50%",
                    background: dot,
                    flexShrink: 0,
                  }}
                />
                <span
                  style={{
                    fontFamily: "Roboto Mono, monospace",
                    fontSize: 11,
                    color: isSelected ? "#ffffff" : "#e0e0e0",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                  }}
                >
                  {asset.uii}
                </span>
              </div>
              <div
                style={{
                  fontFamily: "Inter, sans-serif",
                  fontSize: 10,
                  color: "#9E9E9E",
                  paddingLeft: 11,
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                }}
              >
                {asset.name}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
