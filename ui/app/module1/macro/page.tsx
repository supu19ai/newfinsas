"use client";

import MacroCards from "@/components/module1/MacroCards";

export default function MacroPage() {
  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0, overflowY: "auto" }}>
      <MacroCards compact={true} />
    </div>
  );
}
