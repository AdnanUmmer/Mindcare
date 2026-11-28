"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { EMPTY_FILTERS, lowestFee, saveFilters, searchBody } from "@/lib/directory";
import { rupees } from "@/lib/format";
import type { PublicDoctor, SearchResponse } from "@/lib/types";
import { useCatalog } from "@/lib/use-catalog";

import { DoctorPhoto, FeaturedDoctorCard, Rating } from "./doctor-card";
import { monthLabel, type PublicReview } from "./doctor-reviews";

// One request for the landing page's doctor sections, shared between them.
let featured: Promise<PublicDoctor[]> | null = null;
function loadFeatured(): Promise<PublicDoctor[]> {
  featured ??= api<SearchResponse>("/doctors/search/", {
    method: "POST",
    body: searchBody({ ...EMPTY_FILTERS, sort: "rating" }),
  })
    .then((r) => r.results)
    .catch(() => {
      featured = null;
      return [];
    });
  return featured;
}

function useFeatured(): PublicDoctor[] | null {
  const [doctors, setDoctors] = useState<PublicDoctor[] | null>(null);
  useEffect(() => {
    let live = true;
    void loadFeatured().then((d) => {
      if (live) setDoctors(d);
    });
    return () => {
      live = false;
    };
  }, []);
  return doctors;
}

// --- Hero --------------------------------------------------------------------------------

export function HeroSearch() {
  const router = useRouter();
  const { languages, specialties } = useCatalog();
  const [language, setLanguage] = useState("");
  const [specialty, setSpecialty] = useState("");

  function go(e: React.FormEvent) {
    e.preventDefault();
    saveFilters({ languages: language ? [language] : [], specialty });
    router.push("/doctors");
  }

  const select =
    "w-full appearance-none rounded-xl border-0 bg-transparent px-3 py-3 text-sm text-navy-900 focus:ring-0";
  return (
    <form
      onSubmit={go}
      className="flex flex-col gap-2 rounded-2xl border border-line bg-white p-2 shadow-lg shadow-teal-900/5 sm:flex-row sm:items-center"
    >
      <label className="flex-1 rounded-xl px-1 sm:border-r sm:border-line">
        <span className="block px-3 pt-1 text-xs font-semibold text-navy-600">
          I&apos;d like help with
        </span>
        <select className={select} value={specialty} onChange={(e) => setSpecialty(e.target.value)}>
          <option value="">Not sure yet</option>
          {specialties.map((s) => (
            <option key={s.slug} value={s.slug}>
              {s.name}
            </option>
          ))}
        </select>
      </label>
      <label className="flex-1 rounded-xl px-1">
        <span className="block px-3 pt-1 text-xs font-semibold text-navy-600">
          In this language
        </span>
        <select className={select} value={language} onChange={(e) => setLanguage(e.target.value)}>
          <option value="">Any language</option>
          {languages.map((l) => (
            <option key={l.code} value={l.code}>
              {l.name}
            </option>
          ))}
        </select>
      </label>
      <button
        type="submit"
        className="rounded-xl bg-teal-700 px-6 py-3.5 text-sm font-semibold text-white hover:bg-teal-800"
      >
        Find my doctor
      </button>
    </form>
  );
}

export function HeroCollage() {
  const doctors = useFeatured();
  const [a, b, c] = (doctors ?? []).filter((d) => d.photo_url);
  const tile = "overflow-hidden rounded-3xl bg-teal-100 shadow-xl shadow-teal-900/10";
  const photo = (d: PublicDoctor | undefined, cls: string) =>
    d ? (
      // eslint-disable-next-line @next/next/no-img-element
      <img src={d.photo_url!} alt="" className={`h-full w-full object-cover object-top ${cls}`} />
    ) : (
      <div className="h-full w-full animate-pulse bg-gradient-to-br from-teal-100 to-mint-100" />
    );
  return (
    <div aria-hidden className="relative mx-auto h-[420px] w-full max-w-md">
      <div className="absolute inset-0 -z-10 rounded-[3rem] bg-gradient-to-br from-teal-100 via-mint-100 to-white" />
      <div className={`absolute left-4 top-6 h-60 w-44 ${tile}`}>{photo(a, "")}</div>
      <div className={`absolute right-4 top-0 h-48 w-40 ${tile}`}>{photo(b, "")}</div>
      <div className={`absolute bottom-4 right-10 h-52 w-44 ${tile}`}>{photo(c, "")}</div>
      {a && (
        <div className="absolute bottom-10 left-0 flex items-center gap-3 rounded-2xl bg-white p-3 pr-4 shadow-lg">
          <DoctorPhoto doctor={a} size={40} />
          <div className="text-xs">
            <p className="font-semibold text-navy-900">{a.full_name}</p>
            <Rating doctor={a} compact />
          </div>
        </div>
      )}
      <div className="absolute -right-2 top-[13.5rem] z-10 rounded-2xl bg-white px-4 py-3 text-xs shadow-lg">
        <p className="font-semibold text-mint-700">● Verified by our team</p>
        <p className="text-navy-600">Registration and degree checked</p>
      </div>
    </div>
  );
}

// --- Areas of support ----------------------------------------------------------------

const AREA_ICONS: Record<string, string> = {
  anxiety: "M12 3c3 3 6 4.5 6 9a6 6 0 0 1-12 0c0-4.5 3-6 6-9Z",
  depression: "M4 15a8 8 0 0 1 16 0M8 11h.01M16 11h.01M9 18h6",
  relationships:
    "M8 12a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm8 0a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM2 20c0-3 3-5 6-5s6 2 6 5m0-5c3 0 8 1 8 5",
  stress: "M12 8v4l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z",
  sleep: "M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10Z",
  trauma: "M12 21s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 11c0 5.6-7 10-7 10Z",
  grief: "M12 3v18M5 10l7-7 7 7",
  addiction: "M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3",
};
const DEFAULT_ICON = "M12 21s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 11c0 5.6-7 10-7 10Z";

export function SupportAreas() {
  const router = useRouter();
  const { specialties } = useCatalog();
  if (!specialties.length) return null;
  return (
    <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {specialties.slice(0, 8).map((s) => (
        <li key={s.slug}>
          <button
            type="button"
            onClick={() => {
              saveFilters({ specialty: s.slug });
              router.push("/doctors");
            }}
            className="group flex w-full items-center gap-3 rounded-2xl border border-line bg-white p-4 text-left transition hover:border-teal-700/40 hover:shadow-md"
          >
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-teal-100 text-teal-800 group-hover:bg-teal-700 group-hover:text-white">
              <svg
                aria-hidden
                viewBox="0 0 24 24"
                className="h-5 w-5 fill-none stroke-current"
                strokeWidth={1.8}
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d={AREA_ICONS[s.slug] ?? DEFAULT_ICON} />
              </svg>
            </span>
            <span className="font-semibold text-navy-900">{s.name}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

// --- Featured doctors and client stories ------------------------------------------

export function FeaturedDoctors() {
  const doctors = useFeatured();
  const { specialtyName } = useCatalog();
  if (doctors === null) {
    return (
      <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <li key={i} className="h-80 animate-pulse rounded-3xl bg-white" />
        ))}
      </ul>
    );
  }
  if (!doctors.length) {
    return <p className="text-navy-600">Our first doctors are being verified. Check back soon.</p>;
  }
  return (
    <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
      {doctors.slice(0, 4).map((d) => (
        <FeaturedDoctorCard key={d.id} doctor={d} specialtyName={specialtyName} />
      ))}
    </ul>
  );
}

export function PriceFrom() {
  const doctors = useFeatured();
  const fees = (doctors ?? []).map(lowestFee).filter((f) => f !== null);
  if (!fees.length) return null;
  const min = Math.min(...fees.map((f) => f.paise));
  return <>{rupees(min)}</>;
}

export function ClientStories() {
  const doctors = useFeatured();
  const [stories, setStories] = useState<(PublicReview & { doctor: PublicDoctor })[]>([]);

  useEffect(() => {
    if (!doctors?.length) return;
    let live = true;
    const rated = doctors.filter((d) => d.review_count > 0).slice(0, 6);
    void Promise.all(
      rated.map((d) =>
        api<{ results: PublicReview[] }>(`/doctors/${d.id}/reviews/`)
          .then((r) =>
            r.results.filter((x) => x.text && x.rating >= 4).map((x) => ({ ...x, doctor: d })),
          )
          .catch(() => []),
      ),
    ).then((lists) => {
      // One story per doctor, so the section isn't all about one person.
      if (live) setStories(lists.flatMap((l) => l.slice(0, 1)).slice(0, 3));
    });
    return () => {
      live = false;
    };
  }, [doctors]);

  // Real reviews only: nothing is shown until clients have written some.
  if (!stories.length) return null;
  return (
    <section className="bg-white py-20">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <p className="text-sm font-semibold uppercase tracking-wider text-teal-700">
          In their words
        </p>
        <h2 className="mt-2 text-3xl font-semibold tracking-tight text-navy-900">
          What clients say
        </h2>
        <p className="mt-2 text-navy-600">
          Every review comes from a verified, completed session. We never show who wrote it.
        </p>
        <ul className="mt-10 grid gap-5 md:grid-cols-3">
          {stories.map((s, i) => (
            <li key={i} className="flex flex-col rounded-3xl bg-offwhite p-6">
              <p aria-label={`${s.rating} out of 5`} className="text-amber-500">
                {"★".repeat(s.rating)}
              </p>
              <blockquote className="mt-3 flex-1 text-navy-800">“{s.text}”</blockquote>
              <p className="mt-4 text-sm text-navy-600">
                {s.author} · {monthLabel(s.month)} · about{" "}
                <Link
                  href={`/doctors/${s.doctor.id}`}
                  className="font-semibold text-teal-800 underline"
                >
                  {s.doctor.full_name}
                </Link>
              </p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
