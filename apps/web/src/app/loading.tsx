export default function Loading() {
  return (
    <div className="loading-page" aria-busy="true" aria-label="Loading intelligence">
      <div className="loading-line loading-line--short" />
      <div className="loading-line loading-line--title" />
      <div className="loading-line loading-line--medium" />
      <div className="loading-grid">
        <div className="loading-panel" />
        <div className="loading-panel" />
      </div>
      <span className="sr-only">Loading current intelligence. No data is shown until the request completes.</span>
    </div>
  );
}
