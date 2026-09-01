export default function Loading() {
  return (
    <div className="loading-page" aria-busy="true" aria-label="Loading intelligence">
      <div className="loading-status">
        <span className="loading-status__mark" aria-hidden="true"><span /></span>
        <span className="loading-status__copy">
          <small>Newsroom intelligence</small>
          <strong>Preparing the current view</strong>
        </span>
        <span className="loading-status__signal" aria-hidden="true"><i /><i /><i /></span>
      </div>
      <div className="loading-progress" aria-hidden="true"><span /></div>

      <div className="loading-skeleton" aria-hidden="true">
        <div className="loading-header">
          <div className="loading-line loading-line--short" />
          <div className="loading-line loading-line--title" />
          <div className="loading-line loading-line--medium" />
        </div>

        <div className="loading-controls">
          <span /><span /><span /><span />
        </div>

        <div className="loading-kpis">
          {Array.from({ length: 4 }, (_, index) => (
            <div className="loading-kpi" key={index}>
              <span /><strong />
            </div>
          ))}
        </div>

        <div className="loading-grid">
          <div className="loading-panel loading-panel--chart">
            <div className="loading-panel__head"><span /><span /></div>
            <svg className="loading-chart" viewBox="0 0 640 220" preserveAspectRatio="none">
              <path className="loading-chart__grid" d="M0 45H640M0 100H640M0 155H640M0 210H640" />
              <path className="loading-chart__area" d="M0 177 C60 169 92 119 150 135 S244 72 310 96 S408 52 463 79 S565 42 640 55 L640 210 L0 210 Z" />
              <path className="loading-chart__trace" d="M0 177 C60 169 92 119 150 135 S244 72 310 96 S408 52 463 79 S565 42 640 55" />
              <path className="loading-chart__trace loading-chart__trace--two" d="M0 194 C65 183 99 164 151 171 S236 124 302 142 S397 106 461 120 S560 85 640 98" />
              <path className="loading-chart__line loading-chart__line--one" pathLength="1" d="M0 177 C60 169 92 119 150 135 S244 72 310 96 S408 52 463 79 S565 42 640 55" />
              <path className="loading-chart__line loading-chart__line--two" pathLength="1" d="M0 194 C65 183 99 164 151 171 S236 124 302 142 S397 106 461 120 S560 85 640 98" />
            </svg>
            <div className="loading-chart-bars">
              {Array.from({ length: 9 }, (_, index) => <span key={index} />)}
            </div>
          </div>

          <div className="loading-panel loading-panel--feed">
            <div className="loading-panel__head"><span /><span /></div>
            <div className="loading-feed">
              {Array.from({ length: 5 }, (_, index) => (
                <div className="loading-feed__row" key={index}>
                  <i /><span><b /><small /></span><em />
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="loading-table">
          <div className="loading-table__head"><span /><span /><span /></div>
          {Array.from({ length: 4 }, (_, index) => (
            <div className="loading-table__row" key={index}><span /><span /><span /></div>
          ))}
        </div>
      </div>
      <span className="sr-only">Loading current intelligence. No data is shown until the request completes.</span>
    </div>
  );
}
