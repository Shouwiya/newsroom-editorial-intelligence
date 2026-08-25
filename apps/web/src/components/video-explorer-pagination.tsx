import type { ApiCollection } from "@/lib/types";
import { videoExplorerHref } from "@/lib/video-explorer";

export function VideoExplorerPagination({
  collection,
  params,
  cursorParam = "cursor",
  label = "Video results"
}: {
  collection: ApiCollection<unknown>;
  params: Record<string, string | string[] | undefined>;
  cursorParam?: string;
  label?: string;
}) {
  const pageSize = collection.page_size ?? collection.limit ?? 50;
  const total = collection.total ?? null;
  const page = collection.page ?? 1;
  const totalPages =
    collection.total_pages ??
    (total === null ? null : Math.max(1, Math.ceil(total / pageSize)));
  const start =
    collection.result_start ??
    (collection.items.length ? (page - 1) * pageSize + 1 : 0);
  const end =
    collection.result_end ??
    (collection.items.length ? start + collection.items.length - 1 : 0);
  const previousHref = collection.previous_cursor
    ? videoExplorerHref(params, { [cursorParam]: collection.previous_cursor })
    : null;
  const nextHref = collection.next_cursor
    ? videoExplorerHref(params, { [cursorParam]: collection.next_cursor })
    : null;

  return (
    <nav className="video-pagination" aria-label={`${label} pages`} data-motion-reveal="results">
      <div className="video-pagination__range" aria-live="polite">
        {total === null
          ? `Results ${start}–${end}`
          : `Results ${start}–${end} of ${total}`}
      </div>
      <div className="video-pagination__controls">
        {previousHref ? (
          <a
            className="button button--secondary"
            href={previousHref}
          >
            Previous
          </a>
        ) : (
          <button className="button button--secondary" type="button" disabled>
            Previous
          </button>
        )}
        <span className="video-pagination__page">
          Page {page} of {totalPages ?? "?"}
        </span>
        {nextHref ? (
          <a
            className="button button--secondary"
            href={nextHref}
          >
            Next
          </a>
        ) : (
          <button className="button button--secondary" type="button" disabled>
            Next
          </button>
        )}
      </div>
    </nav>
  );
}
