"use client";

import RegimeTelemetry from "@/components/module3/RegimeTelemetry";
import PositionsTable from "@/components/module3/PositionsTable";
import RiskGate from "@/components/module3/RiskGate";

export default function PositionsPage() {
  return (
    <div style={{ display: "flex", width: "100%", height: "100%", minHeight: 0 }}>
      <RegimeTelemetry />
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
        <PositionsTable />
      </div>
      <RiskGate />
    </div>
  );
}
