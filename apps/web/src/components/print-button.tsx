"use client";

import { Printer } from "lucide-react";

export function PrintButton() {
  return (
    <button className="button print-trigger" type="button" onClick={() => window.print()}>
      <Printer aria-hidden="true" />
      Print or save PDF
    </button>
  );
}
