"use client";

import { useRef, useState } from "react";

import { Button, Card, Notice } from "@/components/ui";
import { api } from "@/lib/api";
import { fileSize, formatDate } from "@/lib/format";
import { DOCUMENT_LABELS, requiredDocuments } from "@/lib/labels";
import type { DocumentType, DoctorDocument, PractitionerType } from "@/lib/types";
import { useSubmit } from "@/lib/use-submit";

const MAX_BYTES = 10 * 1024 * 1024; // matches DOCUMENT_MAX_BYTES on the backend

export function Documents({
  practitionerType,
  documents,
  editable,
  onChange,
}: {
  practitionerType: PractitionerType;
  documents: DoctorDocument[];
  editable: boolean;
  onChange: () => Promise<void>;
}) {
  const types = requiredDocuments(practitionerType);
  return (
    <Card className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-navy-900">Documents</h2>
        <p className="text-sm text-navy-600">
          PDF, JPG or PNG, up to 10 MB each. Only MindCare&apos;s verification team can open these.
          Your profile photo is shown to clients.
        </p>
      </div>
      <ul className="divide-y divide-line">
        {types.map((type) => (
          <DocumentRow
            key={type}
            type={type}
            current={documents.find((d) => d.doc_type === type && d.is_current)}
            editable={editable}
            onChange={onChange}
          />
        ))}
      </ul>
    </Card>
  );
}

function DocumentRow({
  type,
  current,
  editable,
  onChange,
}: {
  type: DocumentType;
  current: DoctorDocument | undefined;
  editable: boolean;
  onChange: () => Promise<void>;
}) {
  const input = useRef<HTMLInputElement>(null);
  const { busy, error, fields, run, setError } = useSubmit();
  const [confirming, setConfirming] = useState(false);
  const accept = type === "photo" ? "image/png,image/jpeg" : "application/pdf,image/png,image/jpeg";

  async function onFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (file.size > MAX_BYTES) {
      setError("That file is larger than 10 MB.");
      return;
    }
    const form = new FormData();
    form.append("doc_type", type);
    form.append("file", file);
    const ok = await run(() => api("/doctor/documents/", { method: "POST", body: form }));
    if (ok !== undefined) await onChange();
  }

  async function remove() {
    if (!current) return;
    await run(() => api(`/doctor/documents/${current.id}/`, { method: "DELETE" }));
    setConfirming(false);
    await onChange();
  }

  return (
    <li className="flex flex-wrap items-center gap-3 py-4">
      <div className="min-w-48 flex-1">
        <p className="font-semibold text-navy-800">{DOCUMENT_LABELS[type]}</p>
        <p className="text-sm text-navy-600">
          {current
            ? `Uploaded ${formatDate(current.uploaded_at)} · ${fileSize(current.size_bytes)}`
            : "Not uploaded yet"}
        </p>
        {(error || fields.file) && (
          <p className="mt-1 text-sm text-error-700">{fields.file?.join(" ") ?? error}</p>
        )}
      </div>
      {editable && (
        <div className="flex gap-2">
          <input
            ref={input}
            type="file"
            accept={accept}
            className="sr-only"
            tabIndex={-1}
            aria-hidden
            onChange={onFile}
          />
          <Button variant="secondary" busy={busy} onClick={() => input.current?.click()}>
            {current ? "Replace" : "Upload"}
            <span className="sr-only"> {DOCUMENT_LABELS[type]}</span>
          </Button>
          {current &&
            (confirming ? (
              <>
                <Button variant="danger" onClick={remove} busy={busy}>
                  Yes, remove
                </Button>
                <Button variant="quiet" onClick={() => setConfirming(false)}>
                  Keep
                </Button>
              </>
            ) : (
              <Button variant="quiet" onClick={() => setConfirming(true)}>
                Remove
              </Button>
            ))}
        </div>
      )}
      {!editable && current && (
        <Notice tone="success">
          <span className="sr-only">{DOCUMENT_LABELS[type]}: </span>Received
        </Notice>
      )}
    </li>
  );
}
