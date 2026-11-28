"use client";

import { useEffect, useState } from "react";

import { api } from "./api";
import type { Language, Specialty } from "./types";

/** Active languages and specialties, for pickers and for showing names instead of codes. */
export function useCatalog() {
  const [languages, setLanguages] = useState<Language[]>([]);
  const [specialties, setSpecialties] = useState<Specialty[]>([]);

  useEffect(() => {
    const ctrl = new AbortController();
    Promise.all([
      api<Language[]>("/catalog/languages/", { signal: ctrl.signal }),
      api<Specialty[]>("/catalog/specialties/", { signal: ctrl.signal }),
    ])
      .then(([langs, specs]) => {
        setLanguages(langs);
        setSpecialties(specs);
      })
      .catch(() => {
        /* pickers stay empty; the page shows its own error if it needs these */
      });
    return () => ctrl.abort();
  }, []);

  const languageName = (code: string) => languages.find((l) => l.code === code)?.name ?? code;
  const specialtyName = (slug: string) => specialties.find((s) => s.slug === slug)?.name ?? slug;

  return { languages, specialties, languageName, specialtyName };
}
