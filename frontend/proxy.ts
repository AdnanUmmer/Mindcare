import { NextResponse, type NextRequest } from "next/server";

/**
 * Optimistic check only: with no session cookie at all, skip loading a signed-in page
 * and go straight to login. Real authentication, MFA and role checks happen in Django
 * on every API call, and in <RequireRole> for which screen to show.
 */
export function proxy(request: NextRequest) {
  if (request.cookies.has("sessionid")) return NextResponse.next();
  const url = request.nextUrl.clone();
  url.pathname = "/login";
  url.search = `?next=${encodeURIComponent(request.nextUrl.pathname)}`;
  return NextResponse.redirect(url);
}

export const config = {
  matcher: [
    "/client/:path*",
    "/doctor/:path*",
    "/admin/:path*",
    "/session/:path*",
    "/privacy",
    "/account",
  ],
};
