import Link from "next/link";

import { EMERGENCY, HELPLINES } from "@/components/crisis";
import {
  ClientStories,
  FeaturedDoctors,
  HeroCollage,
  HeroSearch,
  PriceFrom,
  SupportAreas,
} from "@/components/landing";

const STEPS = [
  {
    title: "Find someone who fits",
    body: "Browse verified doctors by language, what you'd like help with, budget and gender. Not sure? Answer four quick questions and we'll suggest a match.",
    icon: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14Zm10 17-4.3-4.3",
  },
  {
    title: "Pick a time and pay",
    body: "Choose a 50-minute video or chat session at a time that suits you. Pay securely by UPI or card through Razorpay.",
    icon: "M4 7h16v13H4zM4 11h16M9 3v4m6-4v4",
  },
  {
    title: "Talk, privately",
    body: "Join from your browser, no app to install. Your doctor sees only the name you chose, never your phone number or email.",
    icon: "M4 5h16v11H8l-4 4V5Z",
  },
];

const PROMISES = [
  {
    title: "Every doctor is verified",
    body: "We check each psychologist's RCI registration, each psychiatrist's medical council registration, their degree and their ID before they can see anyone.",
  },
  {
    title: "Your contact details stay with us",
    body: "Your doctor never sees your phone number or email. Sessions, chat and messages all happen inside MindCare.",
  },
  {
    title: "Notes are locked away",
    body: "Session notes and chat are encrypted. Only your doctor can read their notes. Our own staff can't open them.",
  },
  {
    title: "Help is always one tap away",
    body: "Crisis helplines are on every booking and session screen. MindCare is not an emergency service.",
  },
];

const FAQ = [
  {
    q: "Who are the doctors on MindCare?",
    a: "Clinical psychologists (registered with the Rehabilitation Council of India), psychiatrists (registered with the National Medical Commission or a state medical council) and counsellors. Our team checks their registration and documents before they can be booked.",
  },
  {
    q: "Will my doctor see my phone number?",
    a: "No. Your doctor sees only the name you choose to show. All messages, chat and video happen inside MindCare.",
  },
  {
    q: "What languages can I have a session in?",
    a: "English, Hindi, Malayalam, Tamil, Kannada and Urdu to start. Every doctor lists the languages they can hold a session in, and we only show you doctors who speak a language you pick.",
  },
  {
    q: "How do video and chat sessions work?",
    a: "Both last 50 minutes. Video runs in your browser on phone or computer; the call isn't recorded. Chat is typed, live, with your doctor. The session opens 10 minutes before the start.",
  },
  {
    q: "What if I need to cancel?",
    a: "Cancelling more than 24 hours before is free. Between 1 and 24 hours before, half the fee applies; less than an hour before, the full fee. If your doctor cancels, you get a full refund.",
  },
  {
    q: "Is MindCare for emergencies?",
    a: `No. If you're in danger or thinking about harming yourself, please call ${EMERGENCY.number} or Tele-MANAS on 14416 (free, 24/7).`,
  },
];

function Icon({ d }: { d: string }) {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      className="h-6 w-6 fill-none stroke-current"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={d} />
    </svg>
  );
}

function SectionHead({
  eyebrow,
  title,
  intro,
}: {
  eyebrow: string;
  title: string;
  intro?: string;
}) {
  return (
    <div className="max-w-2xl">
      <p className="text-sm font-semibold uppercase tracking-wider text-teal-700">{eyebrow}</p>
      <h2 className="mt-2 text-3xl font-semibold tracking-tight text-navy-900 sm:text-4xl">
        {title}
      </h2>
      {intro && <p className="mt-3 text-lg text-navy-600">{intro}</p>}
    </div>
  );
}

export default function Home() {
  return (
    <>
      {/* Hero */}
      <section className="relative overflow-hidden">
        <div className="absolute inset-0 -z-10 bg-gradient-to-b from-teal-100/60 via-offwhite to-offwhite" />
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 pb-16 pt-12 sm:px-6 lg:grid-cols-[1.15fr_1fr] lg:pt-20">
          <div className="space-y-7">
            <p className="inline-flex items-center gap-2 rounded-full bg-white px-3 py-1 text-sm font-medium text-teal-800 shadow-sm ring-1 ring-teal-700/15">
              <span className="h-2 w-2 rounded-full bg-mint-400" /> Online therapy, made for India
            </p>
            <h1 className="text-4xl font-semibold leading-tight tracking-tight text-navy-900 sm:text-5xl">
              Talk to someone who understands you,{" "}
              <span className="text-teal-700">in your language.</span>
            </h1>
            <p className="max-w-xl text-lg leading-relaxed text-navy-600">
              Private video and chat sessions with verified psychologists, counsellors and
              psychiatrists. Book in minutes, from home, at a time that suits you.
            </p>
            <HeroSearch />
            <ul className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-navy-800">
              {[
                "Verified professionals",
                "6 Indian languages",
                "No phone number shared",
                "Video or chat",
              ].map((t) => (
                <li key={t} className="flex items-center gap-2">
                  <span aria-hidden className="text-mint-700">
                    ✓
                  </span>{" "}
                  {t}
                </li>
              ))}
            </ul>
          </div>
          <HeroCollage />
        </div>
      </section>

      {/* Areas of support */}
      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <SectionHead
          eyebrow="Where to start"
          title="What would you like support with?"
          intro="Pick an area to see doctors who work with it. You don't need a diagnosis to book."
        />
        <div className="mt-8">
          <SupportAreas />
        </div>
      </section>

      {/* How it works */}
      <section id="how-it-works" className="scroll-mt-20 bg-white py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <SectionHead
            eyebrow="How it works"
            title="From first click to first session in minutes"
          />
          <ol className="mt-12 grid gap-6 md:grid-cols-3">
            {STEPS.map((s, i) => (
              <li key={s.title} className="relative rounded-3xl bg-offwhite p-7">
                <span className="absolute right-6 top-5 text-5xl font-semibold text-teal-700/10">
                  {i + 1}
                </span>
                <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-teal-700 text-white">
                  <Icon d={s.icon} />
                </span>
                <h3 className="mt-5 text-lg font-semibold text-navy-900">{s.title}</h3>
                <p className="mt-2 text-navy-600">{s.body}</p>
              </li>
            ))}
          </ol>
          <div className="mt-10">
            <Link
              href="/doctors"
              className="inline-flex rounded-xl bg-teal-700 px-6 py-3 font-semibold text-white hover:bg-teal-800"
            >
              Browse doctors
            </Link>
          </div>
        </div>
      </section>

      {/* Featured doctors */}
      <section className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <SectionHead
            eyebrow="Meet our doctors"
            title="Caring professionals, carefully checked"
            intro="Every profile shows qualifications, registration, languages, fees and real reviews."
          />
          <Link
            href="/doctors"
            className="font-semibold text-teal-800 underline underline-offset-4"
          >
            See all doctors
          </Link>
        </div>
        <div className="mt-10">
          <FeaturedDoctors />
        </div>
      </section>

      <ClientStories />

      {/* Safety and privacy */}
      <section id="safety" className="scroll-mt-20 py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="overflow-hidden rounded-[2rem] bg-navy-900 px-6 py-14 text-white sm:px-12">
            <p className="text-sm font-semibold uppercase tracking-wider text-mint-400">
              A safe space
            </p>
            <h2 className="mt-2 max-w-2xl text-3xl font-semibold tracking-tight sm:text-4xl">
              Built around your privacy from day one
            </h2>
            <ul className="mt-10 grid gap-6 sm:grid-cols-2">
              {PROMISES.map((p) => (
                <li key={p.title} className="rounded-2xl bg-white/5 p-6 ring-1 ring-white/10">
                  <h3 className="font-semibold text-white">{p.title}</h3>
                  <p className="mt-2 text-white/75">{p.body}</p>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {/* Pricing */}
      <section id="pricing" className="scroll-mt-20 mx-auto max-w-6xl px-4 pb-20 sm:px-6">
        <div className="grid gap-8 rounded-[2rem] border border-line bg-white p-8 sm:p-12 lg:grid-cols-2">
          <div>
            <SectionHead eyebrow="Clear prices" title="Pay per session. No subscriptions." />
            <p className="mt-6 text-navy-800">
              Sessions start from{" "}
              <span className="text-2xl font-semibold text-navy-900">
                <PriceFrom />
              </span>{" "}
              for 50 minutes. Each doctor sets their own fee, shown upfront on their profile.
            </p>
          </div>
          <dl className="space-y-4 text-sm">
            {[
              ["More than 24 hours before", "Free to cancel"],
              ["1 to 24 hours before", "Half the fee"],
              ["Less than an hour before, or missed", "Full fee"],
              ["If your doctor cancels", "Full refund"],
            ].map(([when, what]) => (
              <div
                key={when}
                className="flex items-center justify-between rounded-2xl bg-offwhite px-5 py-4"
              >
                <dt className="text-navy-800">{when}</dt>
                <dd className="font-semibold text-navy-900">{what}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      {/* FAQ */}
      <section id="faq" className="scroll-mt-20 bg-white py-20">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 sm:px-6 lg:grid-cols-[1fr_1.6fr]">
          <SectionHead
            eyebrow="Questions"
            title="Good to know"
            intro="Can't find your answer? Ask your doctor in your first session."
          />
          <div className="divide-y divide-line rounded-3xl border border-line">
            {FAQ.map((f) => (
              <details key={f.q} className="group px-6 py-5">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-semibold text-navy-900">
                  {f.q}
                  <span aria-hidden className="text-teal-700 transition group-open:rotate-45">
                    +
                  </span>
                </summary>
                <p className="mt-3 text-navy-600">{f.a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      {/* Crisis help and final call to action */}
      <section className="mx-auto max-w-6xl space-y-10 px-4 pt-20 sm:px-6">
        <div className="rounded-3xl bg-gradient-to-br from-teal-700 to-teal-800 px-6 py-12 text-center text-white sm:px-12">
          <h2 className="text-3xl font-semibold tracking-tight">Ready when you are</h2>
          <p className="mx-auto mt-3 max-w-xl text-white/85">
            Reaching out is a strong first step. Take your time choosing; you can browse without an
            account.
          </p>
          <div className="mt-7 flex flex-wrap justify-center gap-3">
            <Link
              href="/doctors"
              className="rounded-xl bg-white px-6 py-3 font-semibold text-teal-800 hover:bg-teal-100"
            >
              Find a doctor
            </Link>
            <Link
              href="/register/doctor"
              className="rounded-xl px-6 py-3 font-semibold text-white ring-1 ring-white/50 hover:bg-white/10"
            >
              I&apos;m a mental health professional
            </Link>
          </div>
        </div>
        <aside
          aria-labelledby="crisis-home"
          className="rounded-3xl border border-teal-700/25 bg-teal-100 px-6 py-5 text-navy-800"
        >
          <h2 id="crisis-home" className="font-semibold">
            Need help right now?
          </h2>
          <p className="mt-1 text-sm">
            MindCare is not an emergency service. If you are in danger or thinking about harming
            yourself, call{" "}
            <a className="font-semibold underline" href={`tel:${EMERGENCY.tel}`}>
              {EMERGENCY.number}
            </a>{" "}
            or a free helpline:{" "}
            {HELPLINES.map((h, i) => (
              <span key={h.number}>
                {i > 0 && ", "}
                {h.name}{" "}
                <a className="font-semibold underline" href={`tel:${h.tel}`}>
                  {h.number}
                </a>
              </span>
            ))}
            .
          </p>
        </aside>
      </section>
    </>
  );
}
