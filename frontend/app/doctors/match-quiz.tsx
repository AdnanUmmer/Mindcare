"use client";

import { useEffect, useRef, useState } from "react";

import type { Filters } from "@/lib/directory";
import type { Language, Specialty } from "@/lib/types";

type Answers = Pick<Filters, "specialty" | "languages" | "session_type" | "max_fee">;

/**
 * "Help me choose": four gentle questions that set the filters. Answers stay in this
 * browser tab (session storage) and are sent only as search filters.
 */
export function MatchQuiz({
  languages,
  specialties,
  onClose,
  onDone,
}: {
  languages: Language[];
  specialties: Specialty[];
  onClose: () => void;
  onDone: (answers: Answers) => void;
}) {
  const [step, setStep] = useState(0);
  const [answers, setAnswers] = useState<Answers>({
    specialty: "",
    languages: [],
    session_type: "any",
    max_fee: "",
  });
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    // No close() on cleanup: it fires the dialog's "close" event, which would dismiss
    // the quiz (React runs effects twice in development). Unmounting removes it anyway.
    const d = dialog.current;
    if (d && !d.open) d.showModal();
  }, []);

  const steps = [
    {
      title: "What would you like help with?",
      hint: "Choose the closest. It only filters the list.",
      body: (
        <Choices
          options={[
            ["", "I'm not sure yet"],
            ...specialties.map((s) => [s.slug, s.name] as [string, string]),
          ]}
          selected={[answers.specialty]}
          onPick={(v) => setAnswers({ ...answers, specialty: v })}
        />
      ),
    },
    {
      title: "Which languages are you comfortable in?",
      hint: "Pick as many as you like.",
      body: (
        <Choices
          options={languages.map((l) => [l.code, l.name] as [string, string])}
          selected={answers.languages}
          onPick={(v) =>
            setAnswers({
              ...answers,
              languages: answers.languages.includes(v)
                ? answers.languages.filter((c) => c !== v)
                : [...answers.languages, v],
            })
          }
        />
      ),
    },
    {
      title: "How would you like to talk?",
      hint: "Both sessions are 50 minutes.",
      body: (
        <Choices
          options={[
            ["video", "Video call"],
            ["chat", "Typed chat"],
            ["any", "Either is fine"],
          ]}
          selected={[answers.session_type]}
          onPick={(v) => setAnswers({ ...answers, session_type: v as Answers["session_type"] })}
        />
      ),
    },
    {
      title: "What's your budget per session?",
      hint: "You'll always see the exact fee before paying.",
      body: (
        <Choices
          options={[
            ["500", "Up to ₹500"],
            ["800", "Up to ₹800"],
            ["1200", "Up to ₹1,200"],
            ["", "No limit"],
          ]}
          selected={[answers.max_fee]}
          onPick={(v) => setAnswers({ ...answers, max_fee: v })}
        />
      ),
    },
  ];
  const current = steps[step]!;
  const last = step === steps.length - 1;

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      aria-labelledby="quiz-title"
      className="m-auto w-[min(36rem,calc(100vw-2rem))] rounded-3xl p-0 shadow-2xl backdrop:bg-navy-900/40"
    >
      <div className="space-y-6 p-6 sm:p-8">
        <div className="flex items-center justify-between">
          <p className="text-sm font-semibold text-teal-700">
            Question {step + 1} of {steps.length}
          </p>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg px-2 py-1 text-navy-600 hover:bg-offwhite"
          >
            <span aria-hidden>✕</span>
            <span className="sr-only">Close</span>
          </button>
        </div>
        <div className="h-1.5 overflow-hidden rounded-full bg-offwhite">
          <div
            className="h-full rounded-full bg-teal-700 transition-all"
            style={{ width: `${((step + 1) / steps.length) * 100}%` }}
          />
        </div>
        <div>
          <h2 id="quiz-title" className="text-2xl font-semibold text-navy-900">
            {current.title}
          </h2>
          <p className="mt-1 text-sm text-navy-600">{current.hint}</p>
        </div>
        {current.body}
        <div className="flex justify-between gap-3 pt-2">
          <button
            type="button"
            onClick={() => (step ? setStep(step - 1) : onClose())}
            className="rounded-xl px-4 py-2.5 text-sm font-semibold text-teal-800 hover:bg-teal-100"
          >
            {step ? "Back" : "Cancel"}
          </button>
          <button
            type="button"
            onClick={() => (last ? onDone(answers) : setStep(step + 1))}
            className="rounded-xl bg-teal-700 px-6 py-2.5 text-sm font-semibold text-white hover:bg-teal-800"
          >
            {last ? "Show my matches" : "Next"}
          </button>
        </div>
      </div>
    </dialog>
  );
}

function Choices({
  options,
  selected,
  onPick,
}: {
  options: [string, string][];
  selected: string[];
  onPick: (value: string) => void;
}) {
  return (
    <div className="grid max-h-72 gap-2 overflow-y-auto sm:grid-cols-2">
      {options.map(([value, label]) => {
        const on = selected.includes(value);
        return (
          <button
            key={value || "none"}
            type="button"
            aria-pressed={on}
            onClick={() => onPick(value)}
            className={`rounded-2xl px-4 py-3 text-left text-sm transition ${
              on
                ? "bg-teal-700 font-semibold text-white"
                : "bg-offwhite text-navy-800 ring-1 ring-line hover:ring-teal-700/50"
            }`}
          >
            {label}
          </button>
        );
      })}
    </div>
  );
}
