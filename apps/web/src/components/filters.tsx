import { Filter, Search, X } from "lucide-react";
import Link from "next/link";

export interface FilterOption {
  value: string;
  label: string;
}

export interface SelectFilter {
  name: string;
  label: string;
  value?: string;
  options: FilterOption[];
}

export function FilterBar({
  action,
  search,
  selects = [],
  hidden = {}
}: {
  action: string;
  search?: { value?: string; placeholder?: string; label?: string };
  selects?: SelectFilter[];
  hidden?: Record<string, string>;
}) {
  const active =
    Boolean(search?.value) || selects.some((select) => Boolean(select.value));
  return (
    <form className="filter-bar" action={action} method="get" role="search">
      {Object.entries(hidden).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      {search ? (
        <label className="search-field">
          <span className="sr-only">{search.label ?? "Search"}</span>
          <Search aria-hidden="true" />
          <input
            type="search"
            name="q"
            defaultValue={search.value}
            placeholder={search.placeholder ?? "Search"}
          />
        </label>
      ) : null}
      <div className="filter-bar__selects">
        {selects.map((select) => (
          <label className="select-field" key={select.name}>
            <span>{select.label}</span>
            <select name={select.name} defaultValue={select.value ?? ""}>
              <option value="">All</option>
              {select.options.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>
      <button className="button button--secondary" type="submit">
        <Filter aria-hidden="true" />
        Apply
      </button>
      {active ? (
        <Link className="button button--quiet" href={action}>
          <X aria-hidden="true" />
          Clear
        </Link>
      ) : null}
    </form>
  );
}

export function Pagination({
  pathname,
  nextCursor,
  previousCursor,
  params
}: {
  pathname: string;
  nextCursor?: string | null;
  previousCursor?: string | null;
  params?: Record<string, string>;
}) {
  const href = (cursor: string) => {
    const query = new URLSearchParams(params);
    query.set("cursor", cursor);
    return `${pathname}?${query.toString()}`;
  };
  if (!nextCursor && !previousCursor) return null;
  return (
    <nav className="pagination" aria-label="Table pages">
      {previousCursor ? (
        <Link className="button button--secondary" href={href(previousCursor)}>
          Previous
        </Link>
      ) : (
        <span />
      )}
      {nextCursor ? (
        <Link className="button button--secondary" href={href(nextCursor)}>
          Next
        </Link>
      ) : null}
    </nav>
  );
}
