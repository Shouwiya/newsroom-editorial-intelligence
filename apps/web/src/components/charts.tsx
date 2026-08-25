import type { TrendPoint } from "@/lib/types";
import { formatCompactNumber, formatDateTime } from "@/lib/format";

function isFiniteNumber(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function finiteValues(points: TrendPoint[]): number[] {
  return points.flatMap((point) => (isFiniteNumber(point.value) ? [point.value] : []));
}

function orderedPoints(points: TrendPoint[]): TrendPoint[] {
  const parsed = points.map((point) => Date.parse(point.timestamp));
  if (!parsed.every(Number.isFinite)) return [...points];

  return points
    .map((point, index) => ({ point, timestamp: parsed[index], index }))
    .sort(
      (left, right) =>
        (left.timestamp ?? 0) - (right.timestamp ?? 0) || left.index - right.index
    )
    .map(({ point }) => point);
}

function createXScale(
  points: TrendPoint[],
  start: number,
  end: number
): (point: TrendPoint, index: number) => number {
  const parsed = points.map((point) => Date.parse(point.timestamp));
  const validTimestamps = parsed.filter(Number.isFinite);
  const firstTimestamp = Math.min(...validTimestamps);
  const lastTimestamp = Math.max(...validTimestamps);
  const useTimestamps =
    validTimestamps.length === points.length &&
    Number.isFinite(firstTimestamp) &&
    lastTimestamp > firstTimestamp;

  return (_point, index) => {
    if (points.length === 1) return (start + end) / 2;
    const position = useTimestamps
      ? ((parsed[index] ?? firstTimestamp) - firstTimestamp) /
        (lastTimestamp - firstTimestamp)
      : index / (points.length - 1);
    return start + position * (end - start);
  };
}

function coordinateSegments(
  points: TrendPoint[],
  valueForPoint: (point: TrendPoint) => number | null | undefined,
  x: (point: TrendPoint, index: number) => number,
  y: (value: number) => number
): string[] {
  const segments: string[] = [];
  let current: string[] = [];

  function finishSegment() {
    if (current.length >= 2) segments.push(current.join(" "));
    current = [];
  }

  points.forEach((point, index) => {
    const value = valueForPoint(point);
    if (!isFiniteNumber(value)) {
      finishSegment();
      return;
    }
    current.push(`${x(point, index).toFixed(1)},${y(value).toFixed(1)}`);
  });
  finishSegment();
  return segments;
}

export function Sparkline({
  points,
  label,
  width = 112,
  height = 32
}: {
  points: TrendPoint[];
  label: string;
  width?: number;
  height?: number;
}) {
  const ordered = orderedPoints(points);
  const values = finiteValues(ordered);
  if (values.length < 2) return <span className="chart-empty">Insufficient data</span>;

  const minimum = Math.min(...values);
  const maximum = Math.max(...values);
  const inset = 3;
  const x = createXScale(ordered, inset, width - inset);
  const y = (value: number) =>
    maximum === minimum
      ? height / 2
      : inset + ((maximum - value) / (maximum - minimum)) * (height - inset * 2);
  const segments = coordinateSegments(ordered, (point) => point.value, x, y);
  const first = values[0] ?? 0;
  const last = values.at(-1) ?? 0;
  const summary = `${label}. ${formatCompactNumber(first)} at the start and ${formatCompactNumber(
    last
  )} at the end across ${values.length} observations.`;

  return (
    <svg
      className="sparkline"
      viewBox={`0 0 ${width} ${height}`}
      width={width}
      height={height}
      role="img"
      aria-label={summary}
    >
      {segments.map((segment, index) => (
        <polyline key={index} points={segment} />
      ))}
    </svg>
  );
}

export function TimelineChart({
  points,
  title,
  description,
  valueLabel = "Views"
}: {
  points: TrendPoint[];
  title: string;
  description?: string;
  valueLabel?: string;
}) {
  const ordered = orderedPoints(points);
  const values = finiteValues(ordered);
  if (values.length < 2) {
    return (
      <div className="chart-placeholder">
        <strong>{title}</strong>
        <span>At least two valid observations are required.</span>
      </div>
    );
  }

  const width = 800;
  const height = 240;
  const padding = { left: 58, right: 16, top: 20, bottom: 36 };
  const domainValues = ordered.flatMap((point) =>
    [point.value, point.baseline, point.lower_bound, point.upper_bound].filter(
      isFiniteNumber
    )
  );
  const minimum = Math.min(0, ...domainValues);
  let maximum = Math.max(0, ...domainValues);
  if (maximum === minimum) maximum = minimum + 1;
  const range = maximum - minimum;
  const x = createXScale(ordered, padding.left, width - padding.right);
  const y = (value: number) =>
    padding.top +
    ((maximum - value) / range) * (height - padding.top - padding.bottom);
  const actualSegments = coordinateSegments(ordered, (point) => point.value, x, y);
  const baselineSegments = coordinateSegments(
    ordered,
    (point) => point.baseline,
    x,
    y
  );
  const hasBaseline = ordered.some((point) => isFiniteNumber(point.baseline));

  return (
    <figure className="timeline-chart" data-motion-reveal="visualization">
      <figcaption>
        <strong>{title}</strong>
        {description ? <span>{description}</span> : null}
      </figcaption>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`${title}. ${valueLabel} across ${values.length} valid observations, from ${formatCompactNumber(
          values[0]
        )} to ${formatCompactNumber(values.at(-1))}.`}
      >
        {[0, 0.5, 1].map((position) => {
          const value = maximum - range * position;
          const lineY = padding.top + position * (height - padding.top - padding.bottom);
          return (
            <g key={position}>
              <line
                className="chart-gridline"
                x1={padding.left}
                x2={width - padding.right}
                y1={lineY}
                y2={lineY}
              />
              <text className="chart-axis-label" x={padding.left - 8} y={lineY + 4}>
                {formatCompactNumber(value)}
              </text>
            </g>
          );
        })}
        {baselineSegments.map((segment, index) => (
          <polyline className="chart-baseline" pathLength="1" points={segment} key={`baseline-${index}`} />
        ))}
        {actualSegments.map((segment, index) => (
          <polyline className="chart-line" pathLength="1" points={segment} key={`actual-${index}`} />
        ))}
        {ordered.map((point, index) =>
          !isFiniteNumber(point.value) ? (
            <line
              className="chart-missing"
              key={`${point.timestamp}-${index}`}
              x1={x(point, index) - 4}
              x2={x(point, index) + 4}
              y1={height - padding.bottom - 4}
              y2={height - padding.bottom + 4}
            />
          ) : (
            <circle
              className={point.estimated ? "chart-point chart-point--estimated" : "chart-point"}
              key={`${point.timestamp}-${index}`}
              cx={x(point, index)}
              cy={y(point.value)}
              r="3"
            >
              <title>{`${formatDateTime(point.timestamp)}: ${formatCompactNumber(
                point.value
              )}${point.estimated ? " (estimated)" : ""}`}</title>
            </circle>
          )
        )}
        <text className="chart-axis-label" x={padding.left} y={height - 10}>
          {formatDateTime(ordered[0]?.timestamp)}
        </text>
        <text
          className="chart-axis-label chart-axis-label--end"
          x={width - padding.right}
          y={height - 10}
        >
          {formatDateTime(ordered.at(-1)?.timestamp)}
        </text>
      </svg>
      <div className="chart-legend" aria-hidden="true">
        <span><i className="legend-line legend-line--actual" />Actual observations</span>
        {hasBaseline ? <span><i className="legend-line legend-line--baseline" />Comparable baseline</span> : null}
        {ordered.some((point) => !isFiniteNumber(point.value)) ? (
          <span><i className="legend-missing" />Missing observation</span>
        ) : null}
      </div>
      <details className="raw-data">
        <summary>Inspect raw chart data</summary>
        <div className="table-scroll" tabIndex={0} role="region" aria-label={`${title} raw data`}>
          <table>
            <thead>
              <tr>
                <th scope="col">Observed</th>
                <th scope="col">{valueLabel}</th>
                <th scope="col">Comparable baseline</th>
                <th scope="col">Validity</th>
              </tr>
            </thead>
            <tbody>
              {ordered.map((point, index) => (
                <tr key={`${point.timestamp}-${index}`}>
                  <td>{formatDateTime(point.timestamp)}</td>
                  <td>{formatCompactNumber(point.value)}</td>
                  <td>{formatCompactNumber(point.baseline)}</td>
                  <td>{point.value === null ? "Missing" : point.estimated ? "Estimated" : "Observed"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}

export function AttentionBar({
  value,
  label
}: {
  value?: number | null;
  label: string;
}) {
  if (value === null || value === undefined) return <span>—</span>;
  const normalized = value > 1 ? Math.min(100, value) : Math.min(100, value * 100);
  return (
    <span className="attention-bar" aria-label={`${label}: ${normalized.toFixed(0)} percent`}>
      <progress
        className="attention-bar__track"
        max={100}
        value={normalized}
        aria-hidden="true"
      />
      <span>{normalized.toFixed(0)}%</span>
    </span>
  );
}
