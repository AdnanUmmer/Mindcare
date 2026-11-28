"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useCallback, useMemo, useState } from "react";

import { BookPanel } from "@/components/book-panel";
import { CrisisBanner } from "@/components/crisis";
import { DoctorPhoto, Rating, Tag, VerifiedBadge } from "@/components/doctor-card";
import { monthLabel, type PublicReview } from "@/components/doctor-reviews";
import { Loading, Notice } from "@/components/ui";
import { api } from "@/lib/api";
import { bookingReturnPath, groupByDay } from "@/lib/directory";
import { formatDateTime, formatTime, istDateKey, rupees } from "@/lib/format";
import { BODY_LABELS, PRACTITIONER_LABELS } from "@/lib/labels";
import { useSession } from "@/lib/session";
import type { PublicDoctor, SessionType } from "@/lib/types";
import { useCatalog } from "@/lib/use-catalog";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";

const DAYS_SHOWN = 14;
const NO_SLOTS: string[] = [];

export function DoctorProfile() {
  const { id } = useParams<{ id: string }>();
  const catalog = useCatalog();
  const fetcher = useCallback(() => api<PublicDoctor>(`/doctors/${id}/`), [id]);
  const { data: doctor, error, setData } = useLoad(fetcher, "We couldn't load this profile.");

  if (error) {
    return (
      <div className="mx-auto max-w-3xl space-y-4 px-4 py-16 sm:px-6">
        <Notice tone="error">This doctor isn&apos;t available on MindCare.</Notice>
        <Link href="/doctors" className="font-semibold text-teal-800 underline">
          Back to all doctors
        </Link>
      </div>
    );
  }
  if (!doctor)
    return (
      <div className="py-20">
        <Loading />
      </div>
    );

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <Link href="/doctors" className="text-sm font-semibold text-teal-800 hover:underline">
        ← All doctors
      </Link>
      <div className="mt-6 grid gap-8 lg:grid-cols-[1fr_400px]">
        <div className="min-w-0 space-y-6">
          <section className="rounded-3xl border border-line bg-white p-6 sm:p-8">
            <div className="flex flex-col gap-6 sm:flex-row">
              <DoctorPhoto doctor={doctor} size={168} shape="rounded" />
              <div className="min-w-0 flex-1 space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-2xl font-semibold tracking-tight text-navy-900 sm:text-3xl">
                    {doctor.full_name}
                  </h1>
                  <VerifiedBadge />
                </div>
                <p className="text-navy-600">
                  {PRACTITIONER_LABELS[doctor.practitioner_type]}
                  {doctor.qualification && ` · ${doctor.qualification}`}
                </p>
                <Rating doctor={doctor} />
                {doctor.registration_body && doctor.registration_number && (
                  <p className="text-sm text-navy-600">
                    Registered with {BODY_LABELS[doctor.registration_body]}, no.{" "}
                    {doctor.registration_number}
                  </p>
                )}
                <MyDoctorToggle doctor={doctor} onChange={setData} />
              </div>
            </div>
            <dl className="mt-6 grid gap-4 border-t border-line pt-6 sm:grid-cols-3">
              <Fact label="Speaks">
                <div className="flex flex-wrap gap-1.5">
                  {doctor.languages.map((l) => (
                    <Tag key={l}>{catalog.languageName(l)}</Tag>
                  ))}
                </div>
              </Fact>
              <Fact label="Session fees (50 min)">
                {doctor.fee_video_paise !== null && <p>Video {rupees(doctor.fee_video_paise)}</p>}
                {doctor.fee_chat_paise !== null && <p>Chat {rupees(doctor.fee_chat_paise)}</p>}
              </Fact>
              <Fact label="Next free">
                {doctor.next_available_at
                  ? formatDateTime(doctor.next_available_at)
                  : "Not in the next 4 weeks"}
              </Fact>
            </dl>
          </section>

          {doctor.specialties.length > 0 && (
            <section className="rounded-3xl border border-line bg-white p-6 sm:p-8">
              <h2 className="text-lg font-semibold text-navy-900">Can help with</h2>
              <div className="mt-3 flex flex-wrap gap-2">
                {doctor.specialties.map((s) => (
                  <Tag key={s} tone="teal">
                    {catalog.specialtyName(s)}
                  </Tag>
                ))}
              </div>
            </section>
          )}

          {doctor.bio && (
            <section className="rounded-3xl border border-line bg-white p-6 sm:p-8">
              <h2 className="text-lg font-semibold text-navy-900">About</h2>
              <p className="mt-3 whitespace-pre-line leading-relaxed text-navy-800">{doctor.bio}</p>
            </section>
          )}

          <section className="rounded-3xl border border-line bg-white p-6 sm:p-8">
            <h2 className="text-lg font-semibold text-navy-900">What to expect</h2>
            <ul className="mt-4 grid gap-4 sm:grid-cols-3">
              {[
                ["50 minutes", "Unhurried time to talk, by video or typed chat."],
                ["From your browser", "No app to install. The room opens 10 minutes early."],
                ["Private", "Your doctor never sees your phone number or email."],
              ].map(([t, b]) => (
                <li key={t} className="rounded-2xl bg-offwhite p-4">
                  <p className="font-semibold text-navy-900">{t}</p>
                  <p className="mt-1 text-sm text-navy-600">{b}</p>
                </li>
              ))}
            </ul>
          </section>

          <Reviews doctor={doctor} />
        </div>

        <aside className="lg:sticky lg:top-24 lg:self-start">
          <BookingWidget doctor={doctor} />
          <div className="mt-6">
            <CrisisBanner />
          </div>
        </aside>
      </div>
    </div>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-semibold uppercase tracking-wide text-navy-600">{label}</dt>
      <dd className="mt-1.5 text-sm text-navy-900">{children}</dd>
    </div>
  );
}

function MyDoctorToggle({
  doctor,
  onChange,
}: {
  doctor: PublicDoctor;
  onChange: (d: PublicDoctor) => void;
}) {
  const { me } = useSession();
  const { busy, run } = useSubmit();
  if (me?.role !== "client") return null;
  async function toggle() {
    const next = doctor.is_my_doctor ? null : doctor.id;
    const ok = await run(() =>
      api("/client/profile/", { method: "PATCH", body: { my_doctor: next } }),
    );
    if (ok !== undefined) onChange({ ...doctor, is_my_doctor: next !== null });
  }
  return (
    <button
      type="button"
      onClick={toggle}
      disabled={busy}
      aria-pressed={doctor.is_my_doctor}
      className="rounded-xl px-3 py-1.5 text-sm font-semibold text-teal-800 ring-1 ring-teal-700/40 hover:bg-teal-100"
    >
      {doctor.is_my_doctor ? "★ My doctor" : "☆ Make this my doctor"}
    </button>
  );
}

function Reviews({ doctor }: { doctor: PublicDoctor }) {
  const fetcher = useCallback(
    () =>
      api<{ rating_average: number | null; review_count: number; results: PublicReview[] }>(
        `/doctors/${doctor.id}/reviews/`,
      ),
    [doctor.id],
  );
  const { data } = useLoad(fetcher);
  return (
    <section className="rounded-3xl border border-line bg-white p-6 sm:p-8">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold text-navy-900">Reviews</h2>
        {data && data.rating_average !== null && (
          <p className="text-sm text-navy-600">
            <span className="text-2xl font-semibold text-navy-900">
              {data.rating_average.toFixed(1)}
            </span>{" "}
            out of 5 · {data.review_count} {data.review_count === 1 ? "review" : "reviews"}
          </p>
        )}
      </div>
      {!data ? (
        <p className="mt-3 text-sm text-navy-600">Loading reviews…</p>
      ) : data.results.length === 0 ? (
        <p className="mt-3 text-sm text-navy-600">
          No reviews yet. Reviews come only from completed sessions.
        </p>
      ) : (
        <ul className="mt-4 space-y-3">
          {data.results.map((r, i) => (
            <li key={i} className="rounded-2xl bg-offwhite p-4">
              <p aria-label={`${r.rating} out of 5`} className="text-amber-500">
                {"★".repeat(r.rating)}
                <span className="text-line">{"★".repeat(5 - r.rating)}</span>
              </p>
              {r.text && <p className="mt-2 whitespace-pre-line text-navy-800">{r.text}</p>}
              <p className="mt-2 text-xs text-navy-600">
                {r.author} · {monthLabel(r.month)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

// --- Booking -----------------------------------------------------------------------------

function BookingWidget({ doctor }: { doctor: PublicDoctor }) {
  const params = useSearchParams();
  const { me, loading } = useSession();
  const offered: SessionType[] = [
    ...(doctor.fee_video_paise !== null ? (["video"] as const) : []),
    ...(doctor.fee_chat_paise !== null ? (["chat"] as const) : []),
  ];
  const wantedType =
    params.get("type") === "chat" ? "chat" : params.get("type") === "video" ? "video" : null;
  const [sessionType, setSessionType] = useState<SessionType>(
    wantedType && offered.includes(wantedType) ? wantedType : (offered[0] ?? "video"),
  );

  const slotFetcher = useCallback(() => {
    const qs = new URLSearchParams({
      session_type: sessionType,
      from: istDateKey(new Date()),
      days: String(DAYS_SHOWN),
    });
    return api<{ slots: string[] }>(`/doctors/${doctor.id}/slots/?${qs}`).then((r) => r.slots);
  }, [doctor.id, sessionType]);
  const slotLoad = useLoad(slotFetcher);
  const slots = slotLoad.error ? NO_SLOTS : slotLoad.data;
  const days = useMemo(() => groupByDay(slots ?? NO_SLOTS), [slots]);

  // Picks belong to the slot list they came from, so switching type clears them.
  const [pickedDay, setPickedDay] = useState<{ from: typeof slotFetcher; day: string } | null>(
    null,
  );
  const [picked, setPicked] = useState<{ from: typeof slotFetcher; at: string } | null>(null);
  // Coming back from sign-in/sign-up: the time picked before is in the URL.
  const returning = params.get("at");
  const chosen =
    picked?.from === slotFetcher
      ? picked.at
      : returning && slots?.includes(returning) && sessionType === wantedType
        ? returning
        : null;
  const day =
    (pickedDay?.from === slotFetcher ? pickedDay.day : null) ??
    (chosen ? istDateKey(chosen) : (days[0]?.[0] ?? null));
  const times = days.find(([d]) => d === day)?.[1] ?? [];

  const fee = sessionType === "video" ? doctor.fee_video_paise : doctor.fee_chat_paise;

  if (!doctor.accepts_bookings || offered.length === 0) {
    return (
      <div className="rounded-3xl border border-line bg-white p-6">
        <Notice>This doctor isn&apos;t taking bookings on MindCare yet.</Notice>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-3xl border border-line bg-white shadow-lg shadow-teal-900/5">
      <div className="bg-gradient-to-br from-teal-700 to-teal-800 px-6 py-5 text-white">
        <p className="text-sm text-white/80">Book a 50-minute session</p>
        <p className="text-2xl font-semibold">{rupees(fee)}</p>
        <Steps current={chosen ? 2 : 1} />
      </div>

      <div className="space-y-5 p-6">
        {offered.length > 1 && (
          <div
            role="group"
            aria-label="Session type"
            className="grid grid-cols-2 rounded-xl bg-offwhite p-1 ring-1 ring-line"
          >
            {offered.map((t) => (
              <button
                key={t}
                type="button"
                aria-pressed={sessionType === t}
                onClick={() => setSessionType(t)}
                className={`rounded-lg py-2 text-sm ${
                  sessionType === t
                    ? "bg-white font-semibold text-teal-800 shadow-sm"
                    : "text-navy-600"
                }`}
              >
                {t === "video" ? "Video call" : "Chat"}
              </button>
            ))}
          </div>
        )}

        {chosen ? (
          <ConfirmStep
            doctor={doctor}
            sessionType={sessionType}
            startAt={chosen}
            signedInClient={me?.role === "client"}
            signedInOther={Boolean(me) && me?.role !== "client"}
            loading={loading}
            onBack={() => setPicked({ from: slotFetcher, at: "" })}
            onTaken={() => {
              setPicked(null);
              void slotLoad.reload();
            }}
          />
        ) : slots === null ? (
          <Loading label="Finding open times" />
        ) : days.length === 0 ? (
          <p className="text-sm text-navy-600">
            No open times in the next two weeks. Please check back soon.
          </p>
        ) : (
          <>
            <div>
              <p className="mb-2 text-sm font-semibold text-navy-900">Choose a day</p>
              <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
                {days.map(([d, list]) => {
                  const date = new Date(`${d}T12:00:00+05:30`);
                  const on = d === day;
                  return (
                    <button
                      key={d}
                      type="button"
                      aria-pressed={on}
                      onClick={() => setPickedDay({ from: slotFetcher, day: d })}
                      className={`flex w-16 shrink-0 flex-col items-center rounded-2xl py-2 text-xs ${
                        on
                          ? "bg-teal-700 text-white"
                          : "bg-offwhite text-navy-800 ring-1 ring-line hover:ring-teal-700/50"
                      }`}
                    >
                      <span>
                        {new Intl.DateTimeFormat("en-IN", {
                          weekday: "short",
                          timeZone: "Asia/Kolkata",
                        }).format(date)}
                      </span>
                      <span className="text-lg font-semibold">{d.slice(8)}</span>
                      <span className={on ? "text-white/80" : "text-navy-600"}>
                        {list.length} free
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
            <div>
              <p className="mb-2 text-sm font-semibold text-navy-900">Choose a time (India time)</p>
              <ul className="grid grid-cols-3 gap-2">
                {times.map((t) => (
                  <li key={t}>
                    <button
                      type="button"
                      aria-label={formatDateTime(t)}
                      onClick={() => setPicked({ from: slotFetcher, at: t })}
                      className="w-full rounded-xl bg-offwhite py-2 text-sm text-navy-800 ring-1 ring-line hover:bg-teal-100 hover:ring-teal-700"
                    >
                      {formatTime(t)}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function Steps({ current }: { current: 1 | 2 }) {
  return (
    <ol className="mt-4 flex items-center gap-2 text-xs">
      {["Choose a time", "Confirm and pay"].map((label, i) => {
        const n = i + 1;
        return (
          <li key={label} className="flex items-center gap-2">
            {i > 0 && <span aria-hidden className="h-px w-5 bg-white/40" />}
            <span
              aria-current={n === current ? "step" : undefined}
              className={`flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-semibold ${
                n <= current ? "bg-white text-teal-800" : "bg-white/20 text-white"
              }`}
            >
              {n < current ? "✓" : n}
            </span>
            <span className={n === current ? "font-semibold" : "text-white/70"}>{label}</span>
          </li>
        );
      })}
    </ol>
  );
}

function ConfirmStep({
  doctor,
  sessionType,
  startAt,
  signedInClient,
  signedInOther,
  loading,
  onBack,
  onTaken,
}: {
  doctor: PublicDoctor;
  sessionType: SessionType;
  startAt: string;
  signedInClient: boolean;
  signedInOther: boolean;
  loading: boolean;
  onBack: () => void;
  onTaken: () => void;
}) {
  if (loading) return <Loading />;
  if (signedInClient) {
    return (
      <BookPanel
        doctor={doctor}
        sessionType={sessionType}
        startAt={startAt}
        onCancel={onBack}
        onTaken={onTaken}
      />
    );
  }
  if (signedInOther) {
    return (
      <Notice>
        Only client accounts can book sessions. Log out and sign in as a client to book.
      </Notice>
    );
  }
  const next = encodeURIComponent(bookingReturnPath(doctor.id, sessionType, startAt));
  return (
    <div className="space-y-4">
      <div className="rounded-2xl bg-offwhite p-4 text-sm">
        <p className="font-semibold text-navy-900">{formatDateTime(startAt)}</p>
        <p className="text-navy-600">
          {sessionType === "video" ? "Video call" : "Chat"} with {doctor.full_name}, 50 minutes
        </p>
      </div>
      <p className="text-sm text-navy-800">
        Almost there. Create a free account to confirm this time. It takes a minute, and your doctor
        never sees your contact details.
      </p>
      <Link
        href={`/register/client?next=${next}`}
        className="block rounded-xl bg-teal-700 px-4 py-3 text-center text-sm font-semibold text-white hover:bg-teal-800"
      >
        Create account and continue
      </Link>
      <Link
        href={`/login?next=${next}`}
        className="block rounded-xl px-4 py-3 text-center text-sm font-semibold text-teal-800 ring-1 ring-teal-700/40 hover:bg-teal-100"
      >
        I already have an account
      </Link>
      <button type="button" onClick={onBack} className="w-full text-sm text-navy-600 underline">
        Choose another time
      </button>
    </div>
  );
}
