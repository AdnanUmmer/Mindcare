/**
 * Launch settings, read when the site is built (frontend/Dockerfile build args).
 *
 * ALLOW_INDEXING=true lets search engines list the public pages. Leave it false until
 * real doctors, legal text and company details are in. Private pages are never indexed.
 */
export const SITE_URL = (process.env.SITE_URL ?? "http://127.0.0.1:3000").replace(/\/$/, "");
export const ALLOW_INDEXING = process.env.ALLOW_INDEXING === "true";

/**
 * DEMO_MODE=true while sample doctors are loaded (manage.py load_showcase_data): every
 * page then says it's a demo. Turn it off once the sample data is removed.
 */
export const DEMO_MODE = process.env.DEMO_MODE === "true";

/** Public pages that search engines may list (once indexing is allowed). */
export const PUBLIC_PAGES = [
  "/",
  "/doctors",
  "/terms",
  "/privacy-policy",
  "/refund-policy",
  "/contact",
];

/** Signed-in and utility areas: never indexed, whatever ALLOW_INDEXING says. */
export const PRIVATE_PREFIXES = [
  "/api/",
  "/client/",
  "/doctor/",
  "/admin/",
  "/session/",
  "/account",
  "/privacy",
  "/mfa/",
  "/reset-password",
  "/verify-email",
];
