import type { VerificationStatus } from "./types";

export type AdminAction = "approve" | "reject" | "request-reupload" | "suspend" | "reinstate";

export const ACTION_INFO: Record<
  AdminAction,
  { label: string; needsReason: boolean; tone: "primary" | "secondary" | "danger"; confirm: string }
> = {
  approve: {
    label: "Approve",
    needsReason: false,
    tone: "primary",
    confirm: "Approve this doctor? They will become visible to clients.",
  },
  "request-reupload": {
    label: "Request changes",
    needsReason: true,
    tone: "secondary",
    confirm: "Send this back to the doctor with your note?",
  },
  reject: {
    label: "Reject",
    needsReason: true,
    tone: "danger",
    confirm: "Reject this application? This is final. Use 'Request changes' for fixable problems.",
  },
  suspend: {
    label: "Suspend",
    needsReason: true,
    tone: "danger",
    confirm: "Suspend this doctor? They will be hidden from clients.",
  },
  reinstate: {
    label: "Reinstate",
    needsReason: false,
    tone: "primary",
    confirm: "Reinstate this doctor? They will be visible to clients again.",
  },
};

/** Mirrors TRANSITIONS in backend/apps/doctors/services.py. */
export function actionsFor(status: VerificationStatus): AdminAction[] {
  switch (status) {
    case "submitted":
      return ["approve", "request-reupload", "reject"];
    case "approved":
      return ["suspend"];
    case "suspended":
      return ["reinstate"];
    default:
      return [];
  }
}
