export interface ResearchTypeCheckData {
  show_title: boolean;
  duration_seconds: number | null;
  duration_reference_seconds: number;
  duration_indication: "unavailable" | "25_minutes_or_more" | "under_25_minutes";
  possible_full_program: boolean;
  publisher_types: string[];
  automatic_duration_decision: false;
}

export function ResearchTypeChecks({ value }: { value: ResearchTypeCheckData }) {
  return <>
    <p>Type evidence checks: show name in title — {value.show_title ? "present" : "absent"}.
      {" "}Duration — {value.duration_indication === "unavailable" ? "unavailable" : value.duration_indication === "25_minutes_or_more" ? "25 minutes or more" : "under 25 minutes"}.
      {value.possible_full_program && " Show title + duration suggest a possible full programme, not a confirmed one."}</p>
    <p>Publisher playlist designation — {value.publisher_types.length ? value.publisher_types.map(type => type.replaceAll("_", " ")).join(" / ") : "not in either approved list"}.
      {" "}Missing playlist membership does not exclude a video; show-specific title or description evidence can still identify it.</p>
    <p>Duration is supporting evidence only, never an automatic clip/full decision. Long clips and short full programmes can overlap.</p>
  </>;
}
