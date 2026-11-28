import Link from "next/link";

import { formatDateTime, rupees } from "@/lib/format";
import { PRACTITIONER_LABELS } from "@/lib/labels";
import type { PublicDoctor, SessionType } from "@/lib/types";

import { StatusPill } from "./ui";

export function DoctorPhoto({ doctor, size = 72 }: { doctor: PublicDoctor; size?: number }) {
  const initials = doctor.full_name
    .split(/\s+/)
    .map((w) => w[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
  if (!doctor.photo_url) {
    return (
      <div
        aria-hidden
        style={{ width: size, height: size }}
        className="flex shrink-0 items-center justify-center rounded-full bg-teal-100 font-semibold text-teal-800"
      >
        {initials}
      </div>
    );
  }
  return (
    // A plain <img>: the photo is behind the client's session cookie, which the
    // next/image optimiser would not send.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={doctor.photo_url}
      alt=""
      width={size}
      height={size}
      className="shrink-0 rounded-full object-cover"
      style={{ width: size, height: size }}
    />
  );
}

export function DoctorCard({
  doctor,
  sessionType,
  languageName,
  specialtyName,
}: {
  doctor: PublicDoctor;
  sessionType: SessionType;
  languageName: (code: string) => string;
  specialtyName: (slug: string) => string;
}) {
  const fee = sessionType === "video" ? doctor.fee_video_paise : doctor.fee_chat_paise;
  return (
    <li className="rounded-2xl border border-line bg-white p-5">
      <div className="flex gap-4">
        <DoctorPhoto doctor={doctor} />
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-lg font-semibold text-navy-900">
              <Link href={`/client/doctors/${doctor.id}`} className="hover:underline">
                {doctor.full_name}
              </Link>
            </h3>
            {doctor.is_my_doctor && <StatusPill tone="success">My doctor</StatusPill>}
          </div>
          <p className="text-sm text-navy-600">
            {PRACTITIONER_LABELS[doctor.practitioner_type]}
            {doctor.qualification && ` · ${doctor.qualification}`}
          </p>
          <p className="text-sm text-navy-800">
            Speaks {doctor.languages.map(languageName).join(", ")}
          </p>
          {doctor.specialties.length > 0 && (
            <p className="text-sm text-navy-600">
              {doctor.specialties.map(specialtyName).join(", ")}
            </p>
          )}
        </div>
      </div>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4 text-sm">
        <p className="text-navy-800">
          <span className="font-semibold">{rupees(fee)}</span> per {sessionType} session
        </p>
        <p className="text-navy-600">
          {doctor.next_available_at
            ? `Next free: ${formatDateTime(doctor.next_available_at)}`
            : "No open times in the next 4 weeks"}
        </p>
        <Link
          href={`/client/doctors/${doctor.id}?type=${sessionType}`}
          className="font-semibold text-teal-800 underline"
        >
          View profile<span className="sr-only"> of {doctor.full_name}</span>
        </Link>
      </div>
    </li>
  );
}
