import Link from "next/link";

import { friendlyWhen, lowestFee } from "@/lib/directory";
import { rupees } from "@/lib/format";
import { PRACTITIONER_LABELS } from "@/lib/labels";
import type { PublicDoctor } from "@/lib/types";

import { StatusPill } from "./ui";

export function DoctorPhoto({
  doctor,
  size = 72,
  shape = "circle",
}: {
  doctor: PublicDoctor;
  size?: number;
  shape?: "circle" | "rounded";
}) {
  const radius = shape === "circle" ? "rounded-full" : "rounded-2xl";
  const initials = doctor.full_name
    .replace(/^Dr\.?\s+/i, "")
    .split(/\s+/)
    .map((w) => w[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
  if (!doctor.photo_url) {
    return (
      <div
        aria-hidden
        style={{ width: size, height: size, fontSize: size / 3 }}
        className={`flex shrink-0 items-center justify-center bg-gradient-to-br from-teal-100 to-mint-100 font-semibold text-teal-800 ${radius}`}
      >
        {initials}
      </div>
    );
  }
  return (
    // A plain <img>: the photo comes from the API through this site's /api proxy.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={doctor.photo_url}
      alt=""
      width={size}
      height={size}
      loading="lazy"
      className={`shrink-0 bg-teal-100 object-cover ${radius}`}
      style={{ width: size, height: size }}
    />
  );
}

export function Rating({ doctor, compact = false }: { doctor: PublicDoctor; compact?: boolean }) {
  if (doctor.rating_average === null || doctor.review_count === 0) {
    return <span className="text-sm text-navy-600">New on MindCare</span>;
  }
  return (
    <span className="inline-flex items-center gap-1 text-sm text-navy-800">
      <span aria-hidden className="text-amber-500">
        ★
      </span>
      <span className="font-semibold">{doctor.rating_average.toFixed(1)}</span>
      <span className="text-navy-600">
        ({doctor.review_count}
        {compact ? ")" : ` ${doctor.review_count === 1 ? "review" : "reviews"})`}
      </span>
    </span>
  );
}

export function Tag({
  children,
  tone = "plain",
}: {
  children: React.ReactNode;
  tone?: "plain" | "teal";
}) {
  const look =
    tone === "teal" ? "bg-teal-100 text-teal-800" : "bg-offwhite text-navy-800 ring-1 ring-line";
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${look}`}
    >
      {children}
    </span>
  );
}

export function VerifiedBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-mint-100 px-2 py-0.5 text-xs font-semibold text-mint-700">
      <svg aria-hidden viewBox="0 0 20 20" className="h-3.5 w-3.5 fill-current">
        <path d="M10 1.5 3.5 4v5.2c0 4 2.8 7.6 6.5 8.8 3.7-1.2 6.5-4.8 6.5-8.8V4L10 1.5Zm-1 11.3L5.8 9.6l1.3-1.3L9 10.2l4-4 1.3 1.3L9 12.8Z" />
      </svg>
      Verified
    </span>
  );
}

/** A doctor in the directory list: photo, credentials, languages, price, next time. */
export function DoctorCard({
  doctor,
  languageName,
  specialtyName,
  highlight,
}: {
  doctor: PublicDoctor;
  languageName: (code: string) => string;
  specialtyName: (slug: string) => string;
  highlight?: string;
}) {
  const fee = lowestFee(doctor);
  const href = `/doctors/${doctor.id}`;
  return (
    <li className="group relative rounded-3xl border border-line bg-white p-5 shadow-sm transition hover:-translate-y-0.5 hover:border-teal-700/40 hover:shadow-md sm:p-6">
      {highlight && (
        <span className="absolute -top-3 left-6 rounded-full bg-teal-700 px-3 py-0.5 text-xs font-semibold text-white">
          {highlight}
        </span>
      )}
      <div className="flex flex-col gap-5 sm:flex-row">
        <Link href={href} className="shrink-0" tabIndex={-1} aria-hidden>
          <DoctorPhoto doctor={doctor} size={120} shape="rounded" />
        </Link>
        <div className="min-w-0 flex-1 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-lg font-semibold text-navy-900">
              <Link href={href} className="after:absolute after:inset-0 hover:underline">
                {doctor.full_name}
              </Link>
            </h3>
            <VerifiedBadge />
            {doctor.is_my_doctor && <StatusPill tone="success">My doctor</StatusPill>}
          </div>
          <p className="text-sm text-navy-600">
            {PRACTITIONER_LABELS[doctor.practitioner_type]}
            {doctor.qualification && ` · ${doctor.qualification}`}
          </p>
          <Rating doctor={doctor} />
          {doctor.bio && <p className="line-clamp-2 text-sm text-navy-800">{doctor.bio}</p>}
          <div className="flex flex-wrap gap-1.5 pt-1">
            {doctor.specialties.slice(0, 3).map((s) => (
              <Tag key={s} tone="teal">
                {specialtyName(s)}
              </Tag>
            ))}
            {doctor.languages.map((l) => (
              <Tag key={l}>{languageName(l)}</Tag>
            ))}
          </div>
        </div>
        <div className="flex shrink-0 flex-row items-end justify-between gap-3 border-t border-line pt-4 sm:w-48 sm:flex-col sm:items-end sm:border-l sm:border-t-0 sm:pl-5 sm:pt-0">
          <div className="sm:text-right">
            {fee && (
              <p className="text-navy-900">
                <span className="text-xs text-navy-600">From </span>
                <span className="text-xl font-semibold">{rupees(fee.paise)}</span>
              </p>
            )}
            <p className="text-xs text-navy-600">
              {[
                doctor.fee_video_paise !== null && "Video",
                doctor.fee_chat_paise !== null && "Chat",
              ]
                .filter(Boolean)
                .join(" · ")}{" "}
              · 50 min
            </p>
          </div>
          <div className="space-y-2 sm:text-right">
            <p className="text-xs text-navy-600">
              {doctor.next_available_at ? (
                <>
                  Next free:{" "}
                  <span className="font-semibold text-mint-700">
                    {friendlyWhen(doctor.next_available_at)}
                  </span>
                </>
              ) : (
                "No open times soon"
              )}
            </p>
            <span className="relative z-10 inline-flex rounded-xl bg-teal-700 px-4 py-2 text-sm font-semibold text-white group-hover:bg-teal-800">
              Book a session
            </span>
          </div>
        </div>
      </div>
    </li>
  );
}

/** A compact card for the landing page's featured doctors. */
export function FeaturedDoctorCard({
  doctor,
  specialtyName,
}: {
  doctor: PublicDoctor;
  specialtyName: (slug: string) => string;
}) {
  const fee = lowestFee(doctor);
  return (
    <li className="group relative overflow-hidden rounded-3xl border border-line bg-white shadow-sm transition hover:-translate-y-1 hover:shadow-lg">
      <div className="aspect-[4/3] overflow-hidden bg-teal-100">
        {doctor.photo_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={doctor.photo_url}
            alt=""
            loading="lazy"
            className="h-full w-full object-cover object-top transition duration-500 group-hover:scale-105"
          />
        ) : (
          <div className="flex h-full items-center justify-center">
            <DoctorPhoto doctor={doctor} size={96} />
          </div>
        )}
      </div>
      <div className="space-y-2 p-5">
        <div className="flex items-center justify-between gap-2">
          <Rating doctor={doctor} compact />
          <VerifiedBadge />
        </div>
        <h3 className="font-semibold text-navy-900">
          <Link href={`/doctors/${doctor.id}`} className="after:absolute after:inset-0">
            {doctor.full_name}
          </Link>
        </h3>
        <p className="text-sm text-navy-600">{PRACTITIONER_LABELS[doctor.practitioner_type]}</p>
        <p className="line-clamp-1 text-sm text-navy-800">
          {doctor.specialties.map(specialtyName).join(", ")}
        </p>
        <div className="flex items-center justify-between border-t border-line pt-3 text-sm">
          {fee && <span className="font-semibold text-navy-900">From {rupees(fee.paise)}</span>}
          {doctor.next_available_at && (
            <span className="text-xs text-mint-700">{friendlyWhen(doctor.next_available_at)}</span>
          )}
        </div>
      </div>
    </li>
  );
}
