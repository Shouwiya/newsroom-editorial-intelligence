import Link from "next/link";
import { FileQuestion } from "lucide-react";

export default function NotFound() {
  return (
    <div className="error-state">
      <FileQuestion aria-hidden="true" />
      <div>
        <h1>Intelligence record not found</h1>
        <p>The item may have been removed, become unavailable, or fallen outside the permitted retention window.</p>
        <Link className="button button--secondary" href="/">Return to Today</Link>
      </div>
    </div>
  );
}
