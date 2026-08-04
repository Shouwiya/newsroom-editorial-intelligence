"use client";

import { Info } from "lucide-react";
import {
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState
} from "react";
import { createPortal } from "react-dom";

const VIEWPORT_MARGIN = 12;
const TOOLTIP_GAP = 8;
const MAX_TOOLTIP_WIDTH = 352;

interface TooltipPosition {
  left: number;
  top: number;
  width: number;
  maxHeight: number;
}

export function FloatingHeaderInformation({
  label,
  text
}: {
  label: string;
  text: string;
}) {
  const tooltipId = useId();
  const triggerRef = useRef<HTMLButtonElement>(null);
  const tooltipRef = useRef<HTMLSpanElement>(null);
  const [open, setOpen] = useState(false);
  const [position, setPosition] = useState<TooltipPosition | null>(null);

  const updatePosition = useCallback(() => {
    const trigger = triggerRef.current;
    const tooltip = tooltipRef.current;
    if (!trigger || !tooltip) return;

    const viewportWidth = window.innerWidth;
    const viewportHeight = window.innerHeight;
    const triggerBounds = trigger.getBoundingClientRect();
    const width = Math.min(
      MAX_TOOLTIP_WIDTH,
      Math.max(0, viewportWidth - VIEWPORT_MARGIN * 2)
    );
    const tooltipHeight = tooltip.getBoundingClientRect().height;
    const left = Math.min(
      Math.max(triggerBounds.left, VIEWPORT_MARGIN),
      Math.max(VIEWPORT_MARGIN, viewportWidth - width - VIEWPORT_MARGIN)
    );
    const below = triggerBounds.bottom + TOOLTIP_GAP;
    const above = triggerBounds.top - tooltipHeight - TOOLTIP_GAP;
    const top =
      below + tooltipHeight <= viewportHeight - VIEWPORT_MARGIN
        ? below
        : Math.max(VIEWPORT_MARGIN, above);

    setPosition({
      left,
      top,
      width,
      maxHeight: Math.max(80, viewportHeight - VIEWPORT_MARGIN * 2)
    });
  }, []);

  useLayoutEffect(() => {
    if (!open) return;
    const frame = window.requestAnimationFrame(updatePosition);
    return () => window.cancelAnimationFrame(frame);
  }, [open, updatePosition]);

  useEffect(() => {
    if (!open) return;

    const reposition = () => updatePosition();
    const closeOutside = (event: PointerEvent) => {
      const target = event.target as Node;
      if (
        !triggerRef.current?.contains(target) &&
        !tooltipRef.current?.contains(target)
      ) {
        setOpen(false);
      }
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    window.addEventListener("resize", reposition);
    window.addEventListener("scroll", reposition, true);
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      window.removeEventListener("resize", reposition);
      window.removeEventListener("scroll", reposition, true);
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [open, updatePosition]);

  const tooltip = open && typeof document !== "undefined" ? (
    <span
      ref={tooltipRef}
      className="header-information__tooltip header-information__tooltip--floating"
      id={tooltipId}
      role="tooltip"
      style={{
        left: position?.left ?? 0,
        top: position?.top ?? 0,
        width: position?.width ?? MAX_TOOLTIP_WIDTH,
        maxHeight: position?.maxHeight,
        visibility: position ? "visible" : "hidden"
      }}
    >
      {text}
    </span>
  ) : null;

  return (
    <span className="header-information">
      <button
        ref={triggerRef}
        className="header-information__trigger"
        type="button"
        aria-label={`About ${label}`}
        aria-expanded={open}
        aria-describedby={open ? tooltipId : undefined}
        onClick={() => setOpen((value) => !value)}
      >
        <Info aria-hidden="true" />
      </button>
      {tooltip ? createPortal(tooltip, document.body) : null}
    </span>
  );
}
