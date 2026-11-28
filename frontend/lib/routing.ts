import type { Me, Role } from "./types";

export const HOME_FOR_ROLE: Record<Role, string> = {
  client: "/client/search",
  doctor: "/doctor",
  admin: "/admin/doctors",
};

/**
 * Where a signed-in user has to go before they can see a page for `allowed` roles.
 * Returns null when they may stay. The backend enforces all of this as well: this only
 * decides which screen to show.
 */
export function gateFor(me: Me | null, allowed: Role[]): string | null {
  if (!me) return "/login";
  if (me.mfa_required && !me.mfa_enrolled) return "/mfa/setup";
  if (me.mfa_enrolled && !me.mfa_verified) return "/mfa/verify";
  if (!allowed.includes(me.role)) return HOME_FOR_ROLE[me.role];
  return null;
}

/** Where to send someone right after a password login or registration. */
export function afterLogin(state: {
  role?: Role;
  mfa_required: boolean;
  mfa_enrolled: boolean;
}): string {
  if (state.mfa_required && !state.mfa_enrolled) return "/mfa/setup";
  if (state.mfa_enrolled) return "/mfa/verify";
  return state.role ? HOME_FOR_ROLE[state.role] : "/";
}

/** Only allow same-site relative paths as a post-login destination. */
export function safeNext(next: string | null | undefined): string | null {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
    return null;
  }
  return next;
}
