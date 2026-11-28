"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ChoiceList } from "@/components/choice-list";
import { RequireRole } from "@/components/guard";
import { Button, Card, Field, Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { fileSize, formatDate, formatDateTime, paiseToInput, rupees, toPaise } from "@/lib/format";
import {
  BODY_LABELS,
  DOCUMENT_LABELS,
  GENDER_LABELS,
  PRACTITIONER_LABELS,
  STATUS_LABELS,
} from "@/lib/labels";
import type { AdminDoctorDetail } from "@/lib/types";
import { useCatalog } from "@/lib/use-catalog";
import { useSubmit } from "@/lib/use-submit";
import { ACTION_INFO, actionsFor, type AdminAction } from "@/lib/verification";

export function Review() {
  return <RequireRole roles={["admin"]}>{() => <ReviewInner />}</RequireRole>;
}

function ReviewInner() {
  const { id } = useParams<{ id: string }>();
  const catalog = useCatalog();
  const [doctor, setDoctor] = useState<AdminDoctorDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<AdminDoctorDetail>(`/admin/doctors/${id}/`)
      .then(setDoctor)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "We couldn't load this doctor."),
      );
  }, [id]);

  if (error) return <Notice tone="error">{error}</Notice>;
  if (!doctor) return <Loading />;

  return (
    <div className="space-y-8">
      <Link href="/admin/doctors" className="text-sm font-semibold text-teal-800 underline">
        Back to the queue
      </Link>
      <PageTitle title={doctor.full_name} />

      <Card className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold text-navy-900">Credentials</h2>
          <StatusPill>{STATUS_LABELS[doctor.verification_status]}</StatusPill>
        </div>
        <dl className="grid gap-4 text-sm sm:grid-cols-2">
          <Item label="Profession">{PRACTITIONER_LABELS[doctor.practitioner_type]}</Item>
          <Item label="Qualification">{doctor.qualification || "Not given"}</Item>
          <Item label="Registration body">
            {doctor.registration_body ? BODY_LABELS[doctor.registration_body] : "Not given"}
            {doctor.registration_state && ` (${doctor.registration_state})`}
          </Item>
          <Item label="Registration number">
            <span className="font-mono">{doctor.registration_number || "Not given"}</span>
          </Item>
          <Item label="Gender">{doctor.gender ? GENDER_LABELS[doctor.gender] : "Not given"}</Item>
          <Item label="Submitted">
            {doctor.submitted_at ? formatDateTime(doctor.submitted_at) : "Not yet"}
          </Item>
        </dl>
        {doctor.register_lookup_url && (
          <p className="text-sm">
            <a
              href={doctor.register_lookup_url}
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold text-teal-800 underline"
            >
              Open the official register
            </a>{" "}
            <span className="text-navy-600">and search for the registration number above.</span>
          </p>
        )}
        {doctor.bio && (
          <div className="text-sm">
            <p className="font-semibold text-navy-800">Bio shown to clients</p>
            <p className="whitespace-pre-line text-navy-800">{doctor.bio}</p>
          </div>
        )}
      </Card>

      <Card className="space-y-3">
        <h2 className="text-lg font-semibold text-navy-900">Documents</h2>
        {doctor.documents.length === 0 ? (
          <p className="text-navy-600">No documents uploaded.</p>
        ) : (
          <ul className="divide-y divide-line">
            {doctor.documents.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div>
                  <p className="font-semibold text-navy-800">{DOCUMENT_LABELS[d.doc_type]}</p>
                  <p className="text-sm text-navy-600">
                    Uploaded {formatDate(d.uploaded_at)} · {fileSize(d.size_bytes)}
                  </p>
                </div>
                <a
                  href={`/api/v1/admin/doctors/${doctor.id}/documents/${d.id}/file/`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-semibold text-teal-800 underline"
                >
                  Open<span className="sr-only"> {DOCUMENT_LABELS[d.doc_type]}</span>
                </a>
              </li>
            ))}
          </ul>
        )}
        <p className="text-sm text-navy-600">
          Every document you open is recorded in the audit log.
        </p>
      </Card>

      <Actions doctor={doctor} onChanged={setDoctor} />

      {doctor.verification_status !== "rejected" && (
        <PracticeForm doctor={doctor} languages={catalog.languages} onSaved={setDoctor} />
      )}

      {doctor.events.length > 0 && (
        <Card className="space-y-3">
          <h2 className="text-lg font-semibold text-navy-900">History</h2>
          <ol className="space-y-3 text-sm">
            {[...doctor.events].reverse().map((e) => (
              <li key={e.at}>
                <p className="text-navy-800">
                  <span className="font-semibold">{STATUS_LABELS[e.to_status]}</span> ·{" "}
                  {formatDateTime(e.at)}
                </p>
                {e.reason && <p className="text-navy-600">{e.reason}</p>}
              </li>
            ))}
          </ol>
        </Card>
      )}
    </div>
  );
}

function Item({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="font-semibold text-navy-800">{label}</dt>
      <dd className="text-navy-800">{children}</dd>
    </div>
  );
}

function Actions({
  doctor,
  onChanged,
}: {
  doctor: AdminDoctorDetail;
  onChanged: (d: AdminDoctorDetail) => void;
}) {
  const actions = actionsFor(doctor.verification_status);
  const [pending, setPending] = useState<AdminAction | null>(null);
  const [reason, setReason] = useState("");
  const { busy, error, fields, run, reset } = useSubmit();

  if (actions.length === 0) return null;
  const info = pending ? ACTION_INFO[pending] : null;

  async function confirm() {
    if (!pending) return;
    const updated = await run(() =>
      api<AdminDoctorDetail>(`/admin/doctors/${doctor.id}/${pending}/`, {
        method: "POST",
        body: { reason },
      }),
    );
    if (updated) {
      onChanged(updated);
      setPending(null);
      setReason("");
    }
  }

  return (
    <Card className="space-y-4">
      <h2 className="text-lg font-semibold text-navy-900">Decision</h2>
      {!pending ? (
        <div className="flex flex-wrap gap-3">
          {actions.map((a) => (
            <Button
              key={a}
              variant={ACTION_INFO[a].tone}
              onClick={() => {
                reset();
                setPending(a);
              }}
            >
              {ACTION_INFO[a].label}
            </Button>
          ))}
        </div>
      ) : (
        <div className="space-y-4">
          <p className="text-navy-800">{info!.confirm}</p>
          {error && !fields.reason && <Notice tone="error">{error}</Notice>}
          {info!.needsReason && (
            <Field
              label="Reason"
              hint="The doctor sees this. Don't include anything about clients."
              errors={fields.reason}
            >
              {(p) => (
                <textarea
                  {...p}
                  rows={3}
                  maxLength={2000}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
              )}
            </Field>
          )}
          <div className="flex gap-3">
            <Button
              variant={info!.tone}
              busy={busy}
              disabled={info!.needsReason && !reason.trim()}
              onClick={confirm}
            >
              Confirm: {info!.label.toLowerCase()}
            </Button>
            <Button variant="quiet" onClick={() => setPending(null)}>
              Cancel
            </Button>
          </div>
        </div>
      )}
    </Card>
  );
}

function PracticeForm({
  doctor,
  languages,
  onSaved,
}: {
  doctor: AdminDoctorDetail;
  languages: { code: string; name: string }[];
  onSaved: (d: AdminDoctorDetail) => void;
}) {
  const { busy, error, fields, run } = useSubmit();
  const [saved, setSaved] = useState(false);
  const [form, setForm] = useState({
    fee_video: paiseToInput(doctor.fee_video_paise),
    fee_chat: paiseToInput(doctor.fee_chat_paise),
    commission:
      doctor.commission_bps_override === null ? "" : String(doctor.commission_bps_override / 100),
    languages: doctor.languages,
    razorpay_account_id: doctor.razorpay_account_id,
  });

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaved(false);
    const commission =
      form.commission.trim() === "" ? null : Math.round(Number(form.commission) * 100);
    const feeVideo = toPaise(form.fee_video);
    const feeChat = toPaise(form.fee_chat);
    const updated = await run(async () => {
      // NaN would serialise as null and silently clear a fee, so stop here instead.
      const bad: Record<string, string[]> = {};
      if (commission !== null && Number.isNaN(commission)) {
        bad.commission_bps_override = ["Enter a percentage, like 15."];
      }
      if (Number.isNaN(feeVideo)) bad.fee_video_paise = ["Enter an amount in rupees."];
      if (Number.isNaN(feeChat)) bad.fee_chat_paise = ["Enter an amount in rupees."];
      if (Object.keys(bad).length) {
        throw new ApiError(400, "Please check the highlighted fields.", bad);
      }
      return api<AdminDoctorDetail>(`/admin/doctors/${doctor.id}/practice/`, {
        method: "PATCH",
        body: {
          fee_video_paise: feeVideo,
          fee_chat_paise: feeChat,
          commission_bps_override: commission,
          languages: form.languages,
          razorpay_account_id: form.razorpay_account_id.trim(),
        },
      });
    });
    if (updated) {
      onSaved(updated);
      setSaved(true);
    }
  }

  return (
    <Card>
      <form onSubmit={onSubmit} className="space-y-5" noValidate>
        <div>
          <h2 className="text-lg font-semibold text-navy-900">
            Fees, commission, payouts and languages
          </h2>
          <p className="text-sm text-navy-600">
            Current fees: video {rupees(doctor.fee_video_paise)}, chat{" "}
            {rupees(doctor.fee_chat_paise)}. Changes are recorded in the audit log.
          </p>
        </div>
        {error && <Notice tone="error">{error}</Notice>}
        {saved && <Notice tone="success">Saved.</Notice>}
        <div className="grid gap-5 sm:grid-cols-3">
          <Field label="Video fee (₹)" errors={fields.fee_video_paise}>
            {(p) => (
              <input
                {...p}
                inputMode="decimal"
                value={form.fee_video}
                onChange={(e) => setForm({ ...form, fee_video: e.target.value })}
              />
            )}
          </Field>
          <Field label="Chat fee (₹)" errors={fields.fee_chat_paise}>
            {(p) => (
              <input
                {...p}
                inputMode="decimal"
                value={form.fee_chat}
                onChange={(e) => setForm({ ...form, fee_chat: e.target.value })}
              />
            )}
          </Field>
          <Field
            label="Commission (%)"
            hint="Blank uses the platform rate."
            errors={fields.commission_bps_override}
          >
            {(p) => (
              <input
                {...p}
                inputMode="decimal"
                value={form.commission}
                onChange={(e) => setForm({ ...form, commission: e.target.value })}
              />
            )}
          </Field>
        </div>
        <Field
          label="Razorpay linked account ID"
          hint="From the doctor's Razorpay Route onboarding (acc_…). Bookings open once this is set."
          errors={fields.razorpay_account_id}
        >
          {(p) => (
            <input
              {...p}
              className={`${p.className} font-mono`}
              value={form.razorpay_account_id}
              onChange={(e) => setForm({ ...form, razorpay_account_id: e.target.value })}
            />
          )}
        </Field>
        <ChoiceList
          legend="Session languages"
          options={languages.map((l) => ({ value: l.code, label: l.name }))}
          value={form.languages}
          onChange={(v) => setForm({ ...form, languages: v })}
          errors={fields.languages}
        />
        <Button type="submit" busy={busy}>
          Save changes
        </Button>
      </form>
    </Card>
  );
}
