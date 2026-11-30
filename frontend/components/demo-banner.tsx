import { DEMO_MODE } from "@/lib/site";

/** Shown on every page while the site runs with sample data (DEMO_MODE=true). */
export function DemoBanner() {
  if (!DEMO_MODE) return null;
  return (
    <div
      role="note"
      className="bg-warn-100 px-4 py-2 text-center text-sm text-warn-800 ring-1 ring-warn-800/20"
    >
      <strong>Demo site.</strong> The doctors, photos and reviews shown are samples for preview, not
      real professionals. Please don&apos;t book or enter real health details.
    </div>
  );
}
