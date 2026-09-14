"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { requestObservationRecheck } from "@/app/_mutations";

export function ObservationRecheck({ channels, permitted, cooldown }: {
  channels: Array<{ id: string; name: string }>; permitted: boolean; cooldown: number;
}) {
  const router = useRouter();
  const [channel, setChannel] = useState("");
  const [duration, setDuration] = useState(60);
  const [running, setRunning] = useState(false);
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (!running || !permitted || !channel) return;
    let disposed = false;
    const end = Date.now() + duration * 60_000;
    let next = 0;
    let busy = false;
    const tick = async () => {
      if (Date.now() >= end) { setRunning(false); setMessage("Timed rechecks ended."); return; }
      if (busy || Date.now() < next || document.visibilityState === "hidden") return;
      busy = true;
      next = Date.now() + Math.max(31, cooldown + 1) * 60_000;
      try {
        const result = await requestObservationRecheck(channel);
        if (disposed) return;
        setMessage(result.message);
        if (result.status === "error") setRunning(false);
        router.refresh();
      } catch {
        if (!disposed) { setRunning(false); setMessage("Recheck failed. Session stopped; check Collection Health."); }
      } finally { busy = false; }
    };
    void tick();
    const timer = window.setInterval(() => { void tick(); }, 30_000);
    return () => { disposed = true; clearInterval(timer); };
  }, [running, permitted, channel, duration, cooldown, router]);
  return <section className="section">
    <h2>Temporary channel rechecks</h2>
    <p>Normal collection already runs every 15 minutes while the worker is running. This optional session requests one channel now, then at most every {Math.max(31, cooldown + 1)} minutes. Existing quota, role and cooldown protections still apply. Keep this tab open and visible; leaving stops future requests, not jobs already queued.</p>
    {!permitted ? <p>Your role can inspect evidence but cannot request collection.</p> : <div className="observation-controls">
      <label>Channel to recheck<select value={channel} disabled={running} onChange={(event) => setChannel(event.target.value)}><option value="">Choose one channel</option>{channels.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Stop after<select value={duration} disabled={running} onChange={(event) => setDuration(Number(event.target.value))}><option value={60}>1 hour</option><option value={120}>2 hours</option></select></label>
      <button className="button button--secondary" type="button" disabled={!channel} onClick={() => { setRunning(!running); setMessage(running ? "Stopped future rechecks. Queued jobs may still complete." : "Starting bounded rechecks…"); }}>{running ? "Stop rechecks" : "Start timed rechecks"}</button>
    </div>}
    <p role="status">{message}</p>
  </section>;
}
