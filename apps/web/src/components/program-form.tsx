"use client";

import { CalendarPlus, LoaderCircle, Trash2 } from "lucide-react";
import { useActionState, useRef, useState } from "react";
import { useFormStatus } from "react-dom";
import type { MutationState } from "@/app/_mutations";
import type {
  ChannelSummary,
  Program,
  ProgramCandidate,
  ProgramSchedule
} from "@/lib/types";

type MutationAction = (
  state: MutationState,
  formData: FormData
) => Promise<MutationState>;

interface EditableSchedule extends Omit<ProgramSchedule, "id"> {
  editorKey: string;
}

const weekdays = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday"
] as const;

function timeValue(value?: string | null) {
  return value?.slice(0, 5) ?? "";
}

function newSchedule(editorKey: string): EditableSchedule {
  return {
    editorKey,
    broadcast_time: "19:00",
    broadcast_days: [],
    effective_start: null,
    effective_end: null,
    expected_upload_start: null,
    expected_upload_end: null,
    timezone: "Asia/Karachi",
    notes: null
  };
}

function SubmitProgramButton({ editing }: { editing: boolean }) {
  const { pending } = useFormStatus();
  return (
    <button className="button" type="submit" disabled={pending}>
      {pending ? <LoaderCircle className="spin" aria-hidden="true" /> : null}
      {editing ? "Save program" : "Create program"}
    </button>
  );
}

function aliasesValue(program?: Program | null) {
  const canonical = program?.canonical_name.normalize("NFKC").toLocaleLowerCase();
  return (program?.aliases ?? [])
    .filter(
      (item) => item.alias.normalize("NFKC").toLocaleLowerCase() !== canonical
    )
    .map((item) => `${item.language ? `[${item.language}] ` : ""}${item.alias}`)
    .join("\n");
}

export function ProgramForm({
  action,
  channels,
  program,
  candidate
}: {
  action: MutationAction;
  channels: ChannelSummary[];
  program?: Program | null;
  candidate?: ProgramCandidate | null;
}) {
  const [state, formAction] = useActionState(action, {
    status: "idle",
    message: ""
  } satisfies MutationState);
  const nextScheduleKey = useRef(1);
  const [schedules, setSchedules] = useState<EditableSchedule[]>(() =>
    program?.schedules.length
      ? program.schedules.map((schedule) => ({
          ...schedule,
          editorKey: schedule.id
        }))
      : []
  );
  const editing = Boolean(program);
  const candidateSetup = Boolean(candidate && !program);

  return (
    <form className="program-form" action={formAction}>
      {program ? <input type="hidden" name="program_id" value={program.id} /> : null}
      {candidateSetup ? (
        <input type="hidden" name="candidate_id" value={candidate?.id} />
      ) : null}
      <fieldset>
        <legend>{editing ? "Program" : "Add program"}</legend>
        <div className="field-grid">
          <label>
            <span>Channel</span>
            <select
              name="channel_id"
              defaultValue={program?.channel_id ?? candidate?.channel_id ?? ""}
              required
              disabled={editing || candidateSetup}
            >
              <option value="" disabled>Select a configured channel</option>
              {channels.map((channel) => (
                <option key={String(channel.id)} value={String(channel.id)}>
                  {channel.name}
                </option>
              ))}
            </select>
            {program || candidateSetup ? (
              <input
                type="hidden"
                name="channel_id"
                value={program?.channel_id ?? candidate?.channel_id}
              />
            ) : null}
          </label>
          <label>
            <span>Program name</span>
            <input
              name="canonical_name"
              defaultValue={program?.canonical_name ?? candidate?.likely_name ?? ""}
              maxLength={240}
              required
            />
          </label>
        </div>
        <p className="form-help">
          Channel and program name are the only required fields. The program name
          automatically becomes an approved exact alias. Configure the evidence below
          once; a program name alone does not identify a full episode.
        </p>
      </fieldset>

      <section className="program-advanced-details" aria-label="Identification setup">
        <div className="program-advanced-details__body">
          <fieldset>
            <legend>Typical full-episode duration (optional)</legend>
            <div className="field-grid">
              <label><span>Minimum minutes</span><input name="typical_duration_min_minutes"
                type="number" min={1} max={1440} step={1}
                defaultValue={program?.typical_duration_min_minutes ?? ""} /></label>
              <label><span>Maximum minutes</span><input name="typical_duration_max_minutes"
                type="number" min={1} max={1440} step={1}
                defaultValue={program?.typical_duration_max_minutes ?? ""} /></label>
            </div>
            <p className="form-help">Leave unknown limits blank. These are saved setup hints,
              not clip/full-program rules; this step does not change classifier predictions.</p>
          </fieldset>
          <fieldset>
            <legend>Identity and state</legend>
            <div className="field-grid">
              <label>
                <span>Alternative program names / spellings</span>
                <textarea
                  name="aliases"
                  rows={5}
                  defaultValue={aliasesValue(program)}
                  placeholder={"[en] Report Card\n[ur] رپورٹ کارڈ\n[mixed] Geo Report Card"}
                />
                <small>
                  One exact alias per line. Optional language prefixes: [en], [ur],
                  [mixed], or [other]. Original multilingual text is preserved.
                </small>
              </label>
              <label>
                <span>Hosts</span>
                <textarea
                  name="hosts"
                  rows={5}
                  defaultValue={(program?.hosts ?? []).map((host) => host.name).join("\n")}
                  placeholder="One host per line"
                />
              </label>
              <label>
                <span>State</span>
                <select
                  name="is_active"
                  defaultValue={program?.is_active === false ? "false" : "true"}
                >
                  <option value="true">Active</option>
                  <option value="false">Inactive</option>
                </select>
              </label>
            </div>
          </fieldset>

          <fieldset>
            <legend>Official YouTube playlist</legend>
            <div className="field-grid">
              <label>
                <span>Playlist ID</span>
                <input
                  name="official_youtube_playlist_id"
                  defaultValue={program?.official_youtube_playlist_id ?? ""}
                  maxLength={128}
                  placeholder="PL…"
                />
              </label>
              <label>
                <span>Playlist URL</span>
                <input
                  name="official_youtube_playlist_url"
                  type="url"
                  defaultValue={program?.official_youtube_playlist_url ?? ""}
                  maxLength={2048}
                  placeholder="https://www.youtube.com/playlist?list=PL…"
                />
              </label>
            </div>
          </fieldset>

          <fieldset>
            <legend>Broadcast schedule</legend>
            <p className="form-help">
              Choose the actual broadcast days, local time and timezone. Optional date
              ranges preserve schedule changes. Upload windows may cross midnight.
              Do not guess missing details. Overlapping periods are rejected.
            </p>
            {schedules.length ? (
              <div className="program-schedule-list">
                {schedules.map((schedule, index) => (
                  <ScheduleEditor
                    key={schedule.editorKey}
                    index={index}
                    schedule={schedule}
                    onRemove={() =>
                      setSchedules((current) =>
                        current.filter((item) => item.editorKey !== schedule.editorKey)
                      )
                    }
                  />
                ))}
              </div>
            ) : (
              <p className="muted">No detailed schedule periods are recorded.</p>
            )}
            <button
              className="button button--secondary"
              type="button"
              onClick={() => {
                const key = `new-${nextScheduleKey.current}`;
                nextScheduleKey.current += 1;
                setSchedules((current) => [...current, {
                  ...newSchedule(key),
                  broadcast_time: timeValue(candidate?.likely_slot) || "19:00"
                }]);
              }}
            >
              <CalendarPlus aria-hidden="true" />
              Add schedule period
            </button>
          </fieldset>

          <fieldset>
            <legend>Newsroom notes</legend>
            <label className="field-wide">
              <span>Notes</span>
              <textarea name="notes" rows={4} defaultValue={program?.notes ?? ""} />
            </label>
          </fieldset>
        </div>
      </section>

      <div className="form-footer">
        <SubmitProgramButton editing={editing} />
        {state.status !== "idle" ? (
          <p
            className={`form-status form-status--${state.status}`}
            role={state.status === "error" ? "alert" : "status"}
          >
            {state.message}
            {state.correlationId ? ` Reference ${state.correlationId}.` : ""}
          </p>
        ) : null}
      </div>
    </form>
  );
}

function ScheduleEditor({
  schedule,
  index,
  onRemove
}: {
  schedule: EditableSchedule;
  index: number;
  onRemove: () => void;
}) {
  return (
    <section className="program-schedule">
      <input type="hidden" name="schedule_index" value={String(index)} />
      <header>
        <h3>Schedule {index + 1}</h3>
        <button
          className="icon-button"
          type="button"
          aria-label={`Remove schedule ${index + 1}`}
          onClick={onRemove}
        >
          <Trash2 aria-hidden="true" />
        </button>
      </header>
      <div className="field-grid program-schedule__times">
        <label>
          <span>Broadcast slot</span>
          <input
            name={`schedule_broadcast_time_${index}`}
            type="time"
            defaultValue={timeValue(schedule.broadcast_time)}
            required
          />
        </label>
        <label>
          <span>Timezone</span>
          <select
            name={`schedule_timezone_${index}`}
            defaultValue={schedule.timezone || "Asia/Karachi"}
          >
            <option value="Asia/Karachi">Asia/Karachi (PKT)</option>
            <option value="UTC">UTC</option>
            <option value="Asia/Dubai">Asia/Dubai</option>
            <option value="Europe/London">Europe/London</option>
            <option value="America/New_York">America/New_York</option>
            {!["Asia/Karachi", "UTC", "Asia/Dubai", "Europe/London", "America/New_York"].includes(schedule.timezone) &&
              <option value={schedule.timezone}>{schedule.timezone}</option>}
          </select>
        </label>
        <label>
          <span>Effective start</span>
          <input
            name={`schedule_effective_start_${index}`}
            type="date"
            defaultValue={schedule.effective_start ?? ""}
          />
        </label>
        <label>
          <span>Effective end</span>
          <input
            name={`schedule_effective_end_${index}`}
            type="date"
            defaultValue={schedule.effective_end ?? ""}
          />
        </label>
        <label>
          <span>Expected upload start</span>
          <input
            name={`schedule_expected_upload_start_${index}`}
            type="time"
            defaultValue={timeValue(schedule.expected_upload_start)}
          />
        </label>
        <label>
          <span>Expected upload end</span>
          <input
            name={`schedule_expected_upload_end_${index}`}
            type="time"
            defaultValue={timeValue(schedule.expected_upload_end)}
          />
        </label>
      </div>
      <fieldset className="program-weekdays">
        <legend>Broadcast days</legend>
        {weekdays.map((day) => (
          <label key={day}>
            <input
              type="checkbox"
              name={`schedule_days_${index}`}
              value={day}
              defaultChecked={schedule.broadcast_days.includes(day)}
            />
            <span>{day.slice(0, 3).toUpperCase()}</span>
          </label>
        ))}
      </fieldset>
      <label className="field-wide">
        <span>Schedule note</span>
        <input
          name={`schedule_notes_${index}`}
          defaultValue={schedule.notes ?? ""}
          maxLength={2000}
        />
      </label>
    </section>
  );
}
