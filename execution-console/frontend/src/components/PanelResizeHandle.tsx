import { useEffect, useRef, useState, type PointerEvent, type KeyboardEvent } from "react";
import { availablePanelWidth, clampPanelWidth, PANEL_LIMITS, widthAfterPointerMove, type PanelName } from "../viewPreferences";

type Props = { panel: PanelName; panelId: string; width: number; onResize: (width: number) => void };
const names: Record<PanelName, string> = { chats: "Chats", activity: "Room and activity", settings: "Settings" };

function renderedWidth(id: string): number {
  return document.getElementById(id)?.getBoundingClientRect().width ?? 0;
}
function maxWidth(panel: PanelName): number {
  const viewport = window.innerWidth;
  const other = panel === "chats" && viewport >= 1120 ? renderedWidth("room-activity-panel")
    : panel === "activity" && viewport >= 1120 ? renderedWidth("chat-history-panel") : 0;
  return availablePanelWidth(panel, viewport, other);
}

export function PanelResizeHandle({ panel, panelId, width, onResize }: Props) {
  const drag = useRef<{ id: number; x: number; initial: number } | null>(null);
  const [active, setActive] = useState(false);
  const [viewport, setViewport] = useState(() => typeof window === "undefined" ? 1280 : window.innerWidth);
  useEffect(() => {
    const resize = () => setViewport(window.innerWidth);
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, []);
  useEffect(() => {
    if (!active) return;
    document.documentElement.classList.add("ec-panel-dragging");
    return () => document.documentElement.classList.remove("ec-panel-dragging");
  }, [active]);
  const finish = () => { drag.current = null; setActive(false); };
  const start = (e: PointerEvent<HTMLDivElement>) => {
    if (!e.isPrimary || e.button !== 0) return;
    e.preventDefault();
    e.currentTarget.focus({preventScroll: true});
    drag.current = {id: e.pointerId, x: e.clientX, initial: renderedWidth(panelId) || width};
    e.currentTarget.setPointerCapture(e.pointerId);
    setActive(true);
  };
  const move = (e: PointerEvent<HTMLDivElement>) => {
    if (drag.current?.id !== e.pointerId) return;
    onResize(widthAfterPointerMove(panel, drag.current.initial, e.clientX - drag.current.x, maxWidth(panel)));
  };
  const end = (e: PointerEvent<HTMLDivElement>) => {
    if (drag.current?.id !== e.pointerId) return;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId);
    finish();
  };
  const keyboard = (e: KeyboardEvent<HTMLDivElement>) => {
    const current = renderedWidth(panelId) || width;
    const maximum = maxWidth(panel);
    let next: number;
    if (e.key === "Home") next = PANEL_LIMITS[panel].min;
    else if (e.key === "End") next = maximum;
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") next = widthAfterPointerMove(panel, current, (e.key === "ArrowRight" ? 1 : -1) * (e.shiftKey ? 50 : 10), maximum);
    else return;
    e.preventDefault();
    onResize(clampPanelWidth(panel, next, maximum));
  };
  // Small-screen drawers use the full viewport width instead of a horizontal splitter.
  if (viewport <= 600 || (panel === "settings" && viewport < 880)) return null;
  const limit = PANEL_LIMITS[panel];
  return <div role="separator" tabIndex={0} aria-orientation="vertical"
    aria-label={`Resize ${names[panel]}`} aria-controls={panelId}
    aria-valuemin={limit.min} aria-valuemax={limit.max} aria-valuenow={width}
    className={`ec-panel-resize-handle ec-panel-resize-${panel}${active ? " is-dragging" : ""}`}
    title={`Drag to resize ${names[panel]}; double-click to reset`}
    onPointerDown={start} onPointerMove={move} onPointerUp={end} onPointerCancel={end}
    onLostPointerCapture={finish} onKeyDown={keyboard}
    onDoubleClick={() => onResize(clampPanelWidth(panel, limit.default, maxWidth(panel)))} />;
}
