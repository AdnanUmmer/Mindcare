"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { BookPanel } from "@/components/book-panel";
import { CrisisBanner } from "@/components/crisis";
import { DoctorPhoto } from "@/components/doctor-card";
import { DoctorReviews } from "@/components/doctor-reviews";
import { RequireRole } from "@/components/guard";
import { Button, Card, Loading, Notice, StatusPill } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatDateTime, formatDayHeading, formatTime, istDateKey, rupees } from "@/lib/format";
import { BODY_LABELS, PRACTITIONER_LABELS } from "@/lib/labels";
import type { PublicDoctor, SessionType } from "@/lib/types";
import { useCatalog } from "@/lib/use-catalog";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";

const DAYS_SHOWN = 14;
const NO_SLOTS: string[] = [];

export function DoctorDetail() {
  return <RequireRole roles={["client"]}>{() => <DoctorDetailInner />}</RequireRole>;
}

/** Group ISO slot times by their India calendar date. Exported for tests. */
export function groupByDay(slots: string[]): [string, string[]][] {
  const days = new Map<string, string[]>();
  for (const s of slots) {
    const key = istDateKey(s);
    days.set(key, [...(days.get(key) ?? []), s]);
  }
  return [...days.entries()];
}

function DoctorDetailInner() {
  const { id } = useParams<{ id: string }>();
  const params = useSearchParams();
  const catalog = useCatalog();
  const [doctor, setDoctor] = useState<PublicDoctor | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sessionType, setSessionType] = useState<SessionType>(
    params.get("type") === "chat" ? "chat" : "video",
  );
  const myDoctor = useSubmit();

  const slotFetcher = useCallback(() => {
    const qs = new URLSearchParams({
      session_type: sessionType,
      from: istDateKey(new Date()),
      days: String(DAYS_SHOWN),
    });
    return api<{ slots: string[] }>(`/doctors/${id}/slots/?${qs}`).then((r) => r.slots);
  }, [id, sessionType]);
  const slotLoad = useLoad(slotFetcher);
  const reloadSlots = slotLoad.reload;
  // If open times can't be read, show none rather than an error: the profile is still useful.
  const slots = slotLoad.error ? NO_SLOTS : slotLoad.data;

  // A picked time belongs to the list it was picked from, so changing session type clears it.
  const [picked, setPicked] = useState<{ from: typeof slotFetcher; at: string } | null>(null);
  const chosen = picked?.from === slotFetcher ? picked.at : null;
  const setChosen = (at: string | null) => setPicked(at ? { from: slotFetcher, at } : null);

  useEffect(() => {
    api<PublicDoctor>(`/doctors/${id}/`)
      .then(setDoctor)
      .catch((err) =>
        setError(
          err instanceof ApiError && err.status === 404
            ? "This doctor isn't available on MindCare."
            : "We couldn't load this profile.",
        ),
      );
  }, [id]);

  const days = useMemo(() => groupByDay(slots ?? NO_SLOTS), [slots]);

  async function toggleMyDoctor() {
    if (!doctor) return;
    const next = doctor.is_my_doctor ? null : doctor.id;
    const ok = await myDoctor.run(() =>
      api("/client/profile/", { method: "PATCH", body: { my_doctor: next } }),
    );
    if (ok !== undefined) setDoctor({ ...doctor, is_my_doctor: next !== null });
  }

  if (error) return <Notice tone="error">{error}</Notice>;
  if (!doctor) return <Loading />;

  const offersVideo = doctor.fee_video_paise !== null;
  const offersChat = doctor.fee_chat_paise !== null;

  return (
    <div className="space-y-8">
      <Link href="/client/search" className="text-sm font-semibold text-teal-800 underline">
        Back to search
      </Link>

      <Card className="space-y-5">
        <div className="flex flex-wrap items-start gap-5">
          <DoctorPhoto doctor={doctor} size={96} />
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-semibold text-navy-900">{doctor.full_name}</h1>
              {doctor.is_my_doctor && <StatusPill tone="success">My doctor</StatusPill>}
            </div>
            <p className="text-navy-600">
              {PRACTITIONER_LABELS[doctor.practitioner_type]}
              {doctor.qualification && ` · ${doctor.qualification}`}
            </p>
            {doctor.registration_body && doctor.registration_number && (
              <p className="text-sm text-navy-600">
                Registered with {BODY_LABELS[doctor.registration_body]}, no.{" "}
                {doctor.registration_number}
              </p>
            )}
          </div>
          <Button variant="secondary" onClick={toggleMyDoctor} busy={myDoctor.busy}>
            {doctor.is_my_doctor ? "Remove as my doctor" : "Make this my doctor"}
          </Button>
        </div>
        {myDoctor.error && <Notice tone="error">{myDoctor.error}</Notice>}
        {doctor.bio && <p className="whitespace-pre-line text-navy-800">{doctor.bio}</p>}
        <dl className="grid gap-4 text-sm sm:grid-cols-3">
          <div>
            <dt className="font-semibold text-navy-800">Languages</dt>
            <dd className="text-navy-600">
              {doctor.languages.map(catalog.languageName).join(", ")}
            </dd>
          </div>
          {doctor.specialties.length > 0 && (
            <div>
              <dt className="font-semibold text-navy-800">Areas of support</dt>
              <dd className="text-navy-600">
                {doctor.specialties.map(catalog.specialtyName).join(", ")}
              </dd>
            </div>
          )}
          <div>
            <dt className="font-semibold text-navy-800">Fees (50 minutes)</dt>
            <dd className="text-navy-600">
              {offersVideo && <>Video {rupees(doctor.fee_video_paise)}</>}
              {offersVideo && offersChat && " · "}
              {offersChat && <>Chat {rupees(doctor.fee_chat_paise)}</>}
            </dd>
          </div>
        </dl>
      </Card>

      <DoctorReviews doctorId={doctor.id} />

      <CrisisBanner />

      <Card className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-navy-900">Open times (India time)</h2>
          <div role="group" aria-label="Session type" className="flex gap-2">
            {(["video", "chat"] as const)
              .filter((t) => (t === "video" ? offersVideo : offersChat))
              .map((t) => (
                <Button
                  key={t}
                  variant={sessionType === t ? "primary" : "secondary"}
                  aria-pressed={sessionType === t}
                  onClick={() => setSessionType(t)}
                >
                  {t === "video" ? "Video" : "Chat"}
                </Button>
              ))}
          </div>
        </div>
        {!doctor.accepts_bookings && (
          <Notice>This doctor isn&apos;t taking bookings on MindCare yet.</Notice>
        )}
        {chosen && (
          <BookPanel
            doctor={doctor}
            sessionType={sessionType}
            startAt={chosen}
            onCancel={() => setChosen(null)}
            onTaken={() => {
              setChosen(null);
              void reloadSlots();
            }}
          />
        )}
        {slots === null ? (
          <Loading label="Finding open times" />
        ) : days.length === 0 ? (
          <p className="text-navy-600">No open times in the next two weeks.</p>
        ) : (
          <div className="space-y-4">
            {days.map(([day, times]) => (
              <div key={day}>
                <h3 className="text-sm font-semibold text-navy-800">
                  {formatDayHeading(times[0]!)}
                </h3>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {times.map((t) => (
                    <li key={t}>
                      {doctor.accepts_bookings ? (
                        <button
                          type="button"
                          aria-pressed={chosen === t}
                          aria-label={formatDateTime(t)}
                          onClick={() => setChosen(t)}
                          className={`rounded-lg border px-3 py-1.5 text-sm ${
                            chosen === t
                              ? "border-teal-700 bg-teal-700 font-semibold text-white"
                              : "border-line bg-white text-navy-800 hover:border-teal-700"
                          }`}
                        >
                          {formatTime(t)}
                        </button>
                      ) : (
                        <span className="inline-block rounded-lg border border-line bg-offwhite px-3 py-1.5 text-sm text-navy-800">
                          {formatTime(t)}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
