"use client";

import AssetRail from "@/components/module1/AssetRail";
import CandleChart from "@/components/module1/CandleChart";
import MacroCards from "@/components/module1/MacroCards";
import { useStore } from "@/lib/store";

export default function ChartPage() {
  const { selectedUii } = useStore();

  return (
    <div style={{ display: "flex", width: "100%", height: "100%", minHeight: 0 }}>
      <AssetRail />
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
        {selectedUii ? (
          <CandleChart />
        ) : (
          <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", color: "#9E9E9E", fontFamily: "Inter, sans-serif", fontSize: 13 }}>
            Select an instrument from the rail
          </div>
        )}
      </div>
      <MacroCards compact={false} />
    </div>
  );
}
