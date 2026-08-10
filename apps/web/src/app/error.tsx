"use client";

import { AlertCircle, RefreshCw } from "lucide-react";
import { useEffect } from "react";

export default function GlobalError({
  error,
  reset
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Newsroom Editorial Intelligence frontend route error", error);
  }, [error]);

  return (
    <div className="error-state" role="alert">
      <AlertCircle aria-hidden="true" />
      <div>
        <h1>This view could not be rendered</h1>
        <p>No substitute analytics are being shown. Retry the request or check system health.</p>
        {error.digest ? <p className="correlation-id">Reference: <code>{error.digest}</code></p> : null}
        <button className="button button--secondary" type="button" onClick={reset}>
          <RefreshCw aria-hidden="true" />
          Retry
        </button>
      </div>
    </div>
  );
}
