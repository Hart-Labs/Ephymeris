import { AnimatePresence, motion } from "framer-motion";
import { ChevronRight } from "lucide-react";
import { useState, type ReactNode } from "react";

import { useIsReport } from "@/features/analytics/report/context";
import { springSnappy } from "@/lib/motion";

/**
 * The graph-tile disclosure: "how to read this", folded away until asked, and open in a report
 * sheet.
 *
 * For education only. A fact about the data ("N runs on other tasks") stays outside.
 */
export function HowToRead({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const report = useIsReport();
  const expanded = report || open;

  return (
    <div className="mt-2 border-t border-halo pt-1.5">
      {!report && (
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          aria-expanded={expanded}
          className="flex w-fit items-center gap-1 font-mono text-[10px] text-static/70 transition-colors hover:text-starlight"
        >
          <motion.span
            animate={{ rotate: expanded ? 90 : 0 }}
            transition={springSnappy}
            className="flex"
            aria-hidden
          >
            <ChevronRight size={11} strokeWidth={1.75} />
          </motion.span>
          how to read this
        </button>
      )}
      <AnimatePresence initial={false}>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={springSnappy}
            className="overflow-hidden"
          >
            <div className="pt-1.5 text-[10px] leading-relaxed text-static/80">
              {children}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
