import { motion } from "framer-motion";
import { Copy, Download, Trash2, TriangleAlert } from "lucide-react";

import { colorForIndex } from "@/features/analytics/view";
import type { TaskEntry } from "./types";

import { TaskGlyph } from "./TaskGlyph";

/**
 * One saved task profile, as a row in the Task landing's list. Each square is one condition, in the
 * series colour it wears everywhere. The row is not a `<button>`: Duplicate and Delete sit on it,
 * and nested buttons are invalid HTML.
 */
export function TaskRow({
  task,
  onOpen,
  onDuplicate,
  onExport,
  onDelete,
}: {
  task: TaskEntry;
  onOpen: () => void;
  onDuplicate: () => void;
  onExport: () => void;
  onDelete: () => void;
}) {
  // A stored file that will not read is listed, never dropped: the sidecar
  // says why (`TaskEntry.unreadable`).
  const unreadable = task.unreadable;
  const ready = task.problems === 0 && unreadable === null;
  return (
    <div className="group relative flex items-center transition-colors hover:bg-nebula/60">
      <button
        type="button"
        onClick={onOpen}
        className="flex min-w-0 flex-1 items-center gap-4 py-2.5 pl-4 pr-2 text-left"
      >
        <motion.span layoutId={`task-glyph-${task.id}`} className="flex shrink-0">
          <TaskGlyph task={task} size={32} />
        </motion.span>

        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13px] font-medium text-starlight">
            {task.name}
          </span>
          {unreadable !== null ? (
            <span
              title={unreadable}
              className="mt-0.5 block truncate font-mono text-[10px] text-status-error"
            >
              will not read: {unreadable}
            </span>
          ) : (
            <span className="mt-0.5 block truncate font-mono text-[9px] uppercase tracking-wide text-static/70">
              {task.category} · {modeLabel(task.selectionMode)}
            </span>
          )}
        </span>

        {/* The condition strip: one square per condition in its own colour. A
            task with no conditions yet shows the gap where they would go. */}
        <span className="hidden w-24 shrink-0 items-center gap-0.5 md:flex" aria-hidden>
          {task.trials === 0 ? (
            <span className="h-1.5 w-full rounded-sm border border-dashed border-halo" />
          ) : (
            Array.from({ length: Math.min(task.trials, 8) }, (_, i) => (
              <span
                key={i}
                className="h-1.5 flex-1 rounded-sm"
                style={{ background: colorForIndex(i) }}
              />
            ))
          )}
        </span>

        <span className="w-36 shrink-0 truncate font-mono text-[10px] text-static">
          {task.trials} condition
          {task.trials === 1 ? "" : "s"}
          {` · ${task.stages === 1 ? "no ramp" : `${task.stages} stages`}`}
        </span>

        <span className="w-14 shrink-0">
          {ready ? (
            <span
              className="flex items-center gap-1 font-mono text-[10px]"
              style={{ color: "var(--color-status-ok)" }}
            >
              <span
                className="size-1.5 rounded-full"
                style={{ background: "var(--color-status-ok)" }}
              />
              ready
            </span>
          ) : (
            <span
              title={
                unreadable !== null
                  ? "This task's file will not read, so it has no sketch to flash"
                  : `${task.problems} problem${task.problems === 1 ? "" : "s"} — it will still flash, but check it first`
              }
              className="flex items-center gap-0.5 font-mono text-[10px] text-status-error"
            >
              <TriangleAlert size={10} strokeWidth={1.75} />
              {unreadable !== null ? "!" : task.problems}
            </span>
          )}
        </span>

        <span className="hidden w-28 shrink-0 truncate font-mono text-[10px] text-static/60 lg:block">
          {editedLabel(task.editedAt)}
        </span>
      </button>

      {/* Revealed on hover, and on keyboard focus — `opacity-0` alone would
          make them focusable but invisible, which is worse than absent. */}
      <span className="flex shrink-0 items-center gap-0.5 pr-3">
        <button
          type="button"
          onClick={onDuplicate}
          title={`Start a new task from ${task.name}`}
          aria-label={`Duplicate ${task.name}`}
          className="rounded-sm p-1.5 text-static opacity-0 transition-opacity hover:text-starlight focus-visible:opacity-100 group-hover:opacity-100"
        >
          <Copy size={13} strokeWidth={1.75} />
        </button>
        <button
          type="button"
          onClick={onExport}
          title={`Export ${task.name} for the lab's other computer`}
          aria-label={`Export ${task.name}`}
          className="rounded-sm p-1.5 text-static opacity-0 transition-opacity hover:text-starlight focus-visible:opacity-100 group-hover:opacity-100"
        >
          <Download size={13} strokeWidth={1.75} />
        </button>
        <button
          type="button"
          onClick={onDelete}
          title={`Delete ${task.name}`}
          aria-label={`Delete ${task.name}`}
          className="rounded-sm p-1.5 text-static opacity-0 transition-opacity hover:text-status-error focus-visible:opacity-100 group-hover:opacity-100"
        >
          <Trash2 size={13} strokeWidth={1.75} />
        </button>
      </span>
    </div>
  );
}

function modeLabel(mode: TaskEntry["selectionMode"]): string {
  return mode === "pool" ? "pool" : mode === "weighted" ? "weighted" : "anti-bias";
}

/**
 * "edited 3d ago", or the date once that stops being useful.
 *
 * Relative only inside a week: past that "edited 43d ago" is arithmetic the
 * reader has to do, and the date is the thing they were going to work out
 * anyway.
 */
function editedLabel(editedAt: string | null): string {
  if (!editedAt) return "never saved";
  const then = Date.parse(editedAt);
  if (Number.isNaN(then)) return "";
  const days = Math.floor((Date.now() - then) / 86_400_000);
  if (days <= 0) return "edited today";
  if (days === 1) return "edited yesterday";
  if (days < 7) return `edited ${days}d ago`;
  return `edited ${editedAt.slice(0, 10)}`;
}
