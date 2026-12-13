"use client";

import { useCallback, useState } from "react";

import { API_BASE, api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { DoctorPrescriptions, Medicine, MedicineCategory, Prescription } from "@/lib/types";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";

import { Button, Card, Checkbox, Field, Notice, StatusPill } from "./ui";

// Prescriptions (decision of 2026-12-13). Who may prescribe is decided by the backend on
// every request; these screens only explain its answer.

const BLANK: Medicine = {
  name: "",
  strength: "",
  dose: "",
  frequency: "",
  duration: "",
  instructions: "",
  category: "O",
};

const CATEGORY_SHORT: Record<MedicineCategory, string> = {
  O: "List O (over the counter)",
  A: "List A (needs video)",
  B: "List B (follow-up only)",
};

function pdfHref(id: string): string {
  return `${API_BASE}/prescriptions/${id}/pdf/`;
}

/** One prescription, as both sides see it. */
function PrescriptionView({
  p,
  onCorrect,
}: {
  p: Prescription;
  onCorrect?: (p: Prescription) => void;
}) {
  return (
    <li className="space-y-2 rounded-xl bg-offwhite p-4 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <p className="font-semibold text-navy-900">{formatDateTime(p.created_at)}</p>
        {p.superseded && <StatusPill tone="warn">Replaced by a correction</StatusPill>}
        {p.supersedes && <StatusPill tone="info">Correction</StatusPill>}
      </div>
      <p className="text-navy-600">
        {p.prescriber.name}, {p.prescriber.qualification} · Reg. no.{" "}
        {p.prescriber.registration_number}
      </p>
      <p className="text-navy-800">
        <span className="font-semibold">Diagnosis:</span> {p.diagnosis}
      </p>
      <ul className="list-disc space-y-1 pl-5 text-navy-800">
        {p.medicines.map((m, i) => (
          <li key={i}>
            <span className="font-semibold">{m.name}</span>
            {m.strength && ` ${m.strength}`}: {m.dose}, {m.frequency}, for {m.duration}
            {m.instructions && `. ${m.instructions}`}
          </li>
        ))}
      </ul>
      {p.advice && (
        <p className="whitespace-pre-wrap text-navy-800">
          <span className="font-semibold">Advice:</span> {p.advice}
        </p>
      )}
      <div className="flex flex-wrap gap-3 pt-1">
        <a
          href={pdfHref(p.id)}
          download
          className="inline-flex items-center rounded-full border border-teal-700 px-4 py-2 font-semibold text-teal-800 hover:bg-teal-100"
        >
          Download PDF
        </a>
        {onCorrect && !p.superseded && (
          <Button variant="quiet" onClick={() => onCorrect(p)}>
            Correct this prescription
          </Button>
        )}
      </div>
    </li>
  );
}

/** The client's prescriptions for one booking. Shows nothing if there are none. */
export function ClientPrescriptions({ bookingId }: { bookingId: string }) {
  const fetcher = useCallback(
    () => api<Prescription[]>(`/client/bookings/${bookingId}/prescriptions/`),
    [bookingId],
  );
  const { data, error } = useLoad(fetcher, "We couldn't load your prescriptions.");
  if (error) return <Notice tone="error">{error}</Notice>;
  if (!data || data.length === 0) return null;
  return (
    <Card className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-navy-900">Your prescriptions</h2>
        <p className="text-sm text-navy-600">
          Only you and your doctor can see these. Show the PDF at any pharmacy. If a prescription
          was corrected, use the newest one.
        </p>
      </div>
      <ol className="space-y-3">
        {data.map((p) => (
          <PrescriptionView key={p.id} p={p} />
        ))}
      </ol>
    </Card>
  );
}

/** The doctor's side, in the session room. Only psychiatrists see it. */
export function DoctorPrescriptions({ bookingId }: { bookingId: string }) {
  const fetcher = useCallback(
    () => api<DoctorPrescriptions>(`/doctor/bookings/${bookingId}/prescriptions/`),
    [bookingId],
  );
  const { data, error: loadError, reload } = useLoad(fetcher, "We couldn't load prescriptions.");
  const [writing, setWriting] = useState(false);
  const [correcting, setCorrecting] = useState<Prescription | null>(null);

  if (loadError) return <Notice tone="error">{loadError}</Notice>;
  if (!data || !data.psychiatrist) return null;

  function startCorrection(p: Prescription) {
    setCorrecting(p);
    setWriting(true);
  }

  return (
    <Card className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-navy-900">Prescriptions</h2>
        <p className="text-sm text-navy-600">
          Under the Telemedicine Practice Guidelines. Use generic names. Schedule X and NDPS
          medicines can&apos;t be prescribed here. Prescriptions can&apos;t be edited; write a
          correction instead.
        </p>
      </div>

      {!data.eligible && (
        <Notice tone="warn">
          <p className="font-semibold">You can&apos;t prescribe for this session yet:</p>
          <ul className="mt-1 list-disc pl-5">
            {data.problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </Notice>
      )}

      {data.results.length > 0 && (
        <ol className="space-y-3">
          {data.results.map((p) => (
            <PrescriptionView
              key={p.id}
              p={p}
              onCorrect={data.eligible ? startCorrection : undefined}
            />
          ))}
        </ol>
      )}

      {data.eligible &&
        (writing ? (
          <PrescriptionForm
            key={correcting?.id ?? "new"}
            bookingId={bookingId}
            state={data}
            correcting={correcting}
            onDone={async () => {
              setWriting(false);
              setCorrecting(null);
              await reload();
            }}
            onCancel={() => {
              setWriting(false);
              setCorrecting(null);
            }}
          />
        ) : (
          <Button onClick={() => setWriting(true)}>Write a prescription</Button>
        ))}
    </Card>
  );
}

function PrescriptionForm({
  bookingId,
  state,
  correcting,
  onDone,
  onCancel,
}: {
  bookingId: string;
  state: DoctorPrescriptions;
  correcting: Prescription | null;
  onDone: () => Promise<void>;
  onCancel: () => void;
}) {
  const [diagnosis, setDiagnosis] = useState(correcting?.diagnosis ?? "");
  const [medicines, setMedicines] = useState<Medicine[]>(
    correcting?.medicines.map((m) => ({ ...BLANK, ...m })) ?? [{ ...BLANK }],
  );
  const [advice, setAdvice] = useState(correcting?.advice ?? "");
  const [followUp, setFollowUp] = useState(correcting?.follow_up ?? "");
  const [confirmed, setConfirmed] = useState(false);
  const { busy, error, fields, run } = useSubmit();

  const allowed = (c: MedicineCategory) =>
    c === "O" || (c === "A" && state.session_type === "video") || (c === "B" && state.follow_up);

  function update(i: number, patch: Partial<Medicine>) {
    setMedicines((list) => list.map((m, j) => (j === i ? { ...m, ...patch } : m)));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const body = {
      diagnosis,
      medicines,
      advice,
      follow_up: followUp,
      confirm_generic_and_not_controlled: confirmed,
      ...(correcting ? { supersedes: correcting.id } : {}),
    };
    const ok = await run(() =>
      api(`/doctor/bookings/${bookingId}/prescriptions/`, { method: "POST", body }),
    );
    if (ok !== undefined) await onDone();
  }

  return (
    <form onSubmit={submit} className="space-y-4 border-t border-line pt-4" noValidate>
      <h3 className="font-semibold text-navy-900">
        {correcting ? "Correct the prescription (the original is kept)" : "New prescription"}
      </h3>
      {error && <Notice tone="error">{error}</Notice>}
      {correcting === null && (
        <p className="text-sm text-navy-600">
          The client&apos;s name, age and sex, your registration and your signature are added
          automatically.
        </p>
      )}
      <Field label="Diagnosis or provisional diagnosis" errors={fields.diagnosis}>
        {(p) => (
          <input
            {...p}
            maxLength={500}
            value={diagnosis}
            onChange={(e) => setDiagnosis(e.target.value)}
          />
        )}
      </Field>

      <fieldset className="space-y-4">
        <legend className="font-semibold text-navy-800">Medicines</legend>
        {medicines.map((m, i) => (
          <div key={i} className="space-y-3 rounded-xl bg-offwhite p-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Generic name" hint="For example, Escitalopram.">
                {(p) => (
                  <input
                    {...p}
                    maxLength={120}
                    value={m.name}
                    onChange={(e) => update(i, { name: e.target.value })}
                  />
                )}
              </Field>
              <Field label="Strength" hint="For example, 10 mg.">
                {(p) => (
                  <input
                    {...p}
                    maxLength={40}
                    value={m.strength}
                    onChange={(e) => update(i, { strength: e.target.value })}
                  />
                )}
              </Field>
              <Field label="Dose">
                {(p) => (
                  <input
                    {...p}
                    maxLength={60}
                    value={m.dose}
                    onChange={(e) => update(i, { dose: e.target.value })}
                  />
                )}
              </Field>
              <Field label="How often">
                {(p) => (
                  <input
                    {...p}
                    maxLength={60}
                    value={m.frequency}
                    onChange={(e) => update(i, { frequency: e.target.value })}
                  />
                )}
              </Field>
              <Field label="For how long">
                {(p) => (
                  <input
                    {...p}
                    maxLength={40}
                    value={m.duration}
                    onChange={(e) => update(i, { duration: e.target.value })}
                  />
                )}
              </Field>
              <Field label="Category">
                {(p) => (
                  <select
                    {...p}
                    value={m.category}
                    onChange={(e) => update(i, { category: e.target.value as MedicineCategory })}
                  >
                    {(Object.keys(CATEGORY_SHORT) as MedicineCategory[]).map((c) => (
                      <option key={c} value={c} disabled={!allowed(c)}>
                        {CATEGORY_SHORT[c]}
                        {allowed(c) ? "" : " (not for this session)"}
                      </option>
                    ))}
                  </select>
                )}
              </Field>
            </div>
            <Field label="Instructions (optional)">
              {(p) => (
                <input
                  {...p}
                  maxLength={200}
                  value={m.instructions}
                  onChange={(e) => update(i, { instructions: e.target.value })}
                />
              )}
            </Field>
            {medicines.length > 1 && (
              <Button
                variant="quiet"
                onClick={() => setMedicines((list) => list.filter((_, j) => j !== i))}
              >
                Remove this medicine
              </Button>
            )}
          </div>
        ))}
        {fields.medicines && (
          <p className="text-sm text-error-700">
            Please fill in the name, dose, how often and how long for every medicine.
          </p>
        )}
        {medicines.length < 15 && (
          <Button
            variant="secondary"
            onClick={() => setMedicines((list) => [...list, { ...BLANK }])}
          >
            Add another medicine
          </Button>
        )}
      </fieldset>

      <Field label="Advice (optional)" errors={fields.advice}>
        {(p) => (
          <textarea
            {...p}
            rows={3}
            maxLength={2000}
            value={advice}
            onChange={(e) => setAdvice(e.target.value)}
          />
        )}
      </Field>
      <Field
        label="Follow-up (optional)"
        hint="For example, review in 4 weeks."
        errors={fields.follow_up}
      >
        {(p) => (
          <input
            {...p}
            maxLength={200}
            value={followUp}
            onChange={(e) => setFollowUp(e.target.value)}
          />
        )}
      </Field>
      <Checkbox
        checked={confirmed}
        onChange={setConfirmed}
        label="I confirm I've prescribed by generic name, that nothing here is a Schedule X or NDPS medicine, and that a teleconsultation was enough to prescribe these."
        errors={fields.confirm_generic_and_not_controlled}
      />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" busy={busy} disabled={!confirmed}>
          {correcting ? "Issue correction" : "Issue prescription"}
        </Button>
        <Button variant="quiet" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
