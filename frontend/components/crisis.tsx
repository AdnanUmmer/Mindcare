/**
 * Crisis support (PRD §8). Shown in full on every booking and session screen, and in
 * the footer of every page.
 *
 * VERIFY BEFORE LAUNCH: the PRD asks for these numbers to be re-checked before go-live.
 */
export const HELPLINES = [
  { name: "Tele-MANAS (24/7, free)", number: "14416", tel: "14416" },
  { name: "iCall", number: "9152987821", tel: "+919152987821" },
  { name: "Vandrevala Foundation", number: "1860-2662-345", tel: "18602662345" },
  { name: "AASRA", number: "16000", tel: "16000" },
] as const;

export const EMERGENCY = { name: "Emergency", number: "112", tel: "112" } as const;

export function CrisisBanner() {
  return (
    <aside
      aria-labelledby="crisis-heading"
      className="rounded-2xl border border-teal-700/25 bg-teal-100 px-5 py-4 text-navy-800"
    >
      <h2 id="crisis-heading" className="text-base font-semibold">
        Need help right now?
      </h2>
      <p className="mt-1 text-sm">
        MindCare is not an emergency service. If you are in danger or thinking about harming
        yourself, please call{" "}
        <a className="font-semibold underline" href={`tel:${EMERGENCY.tel}`}>
          {EMERGENCY.number}
        </a>{" "}
        or a free helpline:
      </p>
      <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {HELPLINES.map((h) => (
          <li key={h.number}>
            {h.name}:{" "}
            <a className="font-semibold underline" href={`tel:${h.tel}`}>
              {h.number}
            </a>
          </li>
        ))}
      </ul>
    </aside>
  );
}

/** One line of crisis help, for small spaces (loading and error screens). */
export function CrisisLine() {
  return (
    <p className="text-sm text-navy-800">
      In a crisis, call{" "}
      <a className="font-semibold underline" href={`tel:${EMERGENCY.tel}`}>
        {EMERGENCY.number}
      </a>{" "}
      or Tele-MANAS on{" "}
      <a className="font-semibold underline" href={`tel:${HELPLINES[0].tel}`}>
        {HELPLINES[0].number}
      </a>{" "}
      (free, 24/7).
    </p>
  );
}

export function HelplineFooter() {
  return (
    <footer className="mt-16 border-t border-line bg-white">
      <div className="mx-auto max-w-5xl space-y-2 px-4 py-6 text-sm text-navy-600 sm:px-6">
        <p>
          <span className="font-semibold text-navy-800">Not for emergencies.</span> In a crisis call{" "}
          <a className="font-semibold text-navy-800 underline" href={`tel:${EMERGENCY.tel}`}>
            {EMERGENCY.number}
          </a>{" "}
          or Tele-MANAS on{" "}
          <a className="font-semibold text-navy-800 underline" href="tel:14416">
            14416
          </a>{" "}
          (free, 24/7).
        </p>
        <p>© MindCare</p>
      </div>
    </footer>
  );
}
