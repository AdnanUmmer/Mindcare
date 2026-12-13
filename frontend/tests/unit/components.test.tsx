import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CrisisBanner, HELPLINES } from "@/components/crisis";
import type { Me } from "@/lib/types";

// --- next/navigation and the session are mocked per test ---------------------------

const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: vi.fn() }),
  usePathname: () => "/doctor",
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({}),
}));

let session: { me: Me | null; loading: boolean } = { me: null, loading: false };
const refresh = vi.fn(async () => session.me);
vi.mock("@/lib/session", () => ({
  useSession: () => ({ ...session, refresh, logout: vi.fn() }),
}));

beforeEach(() => {
  replace.mockReset();
  refresh.mockClear();
  session = { me: null, loading: false };
});

function me(partial: Partial<Me>): Me {
  return {
    id: "u1",
    role: "doctor",
    email: "",
    phone: "",
    full_name: "Dr Test",
    display_name: "",
    mfa_required: true,
    mfa_enrolled: true,
    mfa_verified: true,
    email_verified: true,
    date_of_birth: null,
    sex: "",
    ...partial,
  };
}

describe("CrisisBanner", () => {
  it("lists every PRD helpline and 112 as tappable phone links", () => {
    render(<CrisisBanner />);
    for (const h of HELPLINES) {
      expect(screen.getByRole("link", { name: h.number })).toHaveAttribute("href", `tel:${h.tel}`);
    }
    expect(screen.getByRole("link", { name: "112" })).toHaveAttribute("href", "tel:112");
    expect(screen.getByText(/not an emergency service/i)).toBeInTheDocument();
  });

  it("includes the PRD numbers exactly", () => {
    expect(HELPLINES.map((h) => h.number)).toEqual([
      "14416",
      "9152987821",
      "1860-2662-345",
      "16000",
    ]);
  });
});

describe("RequireRole", async () => {
  const { RequireRole } = await import("@/components/guard");
  const page = () => (
    <RequireRole roles={["doctor"]}>{() => <p>Secret doctor page</p>}</RequireRole>
  );

  it("sends a signed-out visitor to login with a return path", async () => {
    render(page());
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login?next=%2Fdoctor"));
    expect(screen.queryByText("Secret doctor page")).not.toBeInTheDocument();
  });

  it("never renders the page for the wrong role", async () => {
    session.me = me({ role: "client", mfa_required: false });
    render(page());
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/doctors"));
    expect(screen.queryByText("Secret doctor page")).not.toBeInTheDocument();
  });

  it("holds a doctor without MFA at the setup screen", async () => {
    session.me = me({ mfa_enrolled: false, mfa_verified: false });
    render(page());
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/mfa/setup"));
    expect(screen.queryByText("Secret doctor page")).not.toBeInTheDocument();
  });

  it("renders for the right, fully verified role", () => {
    session.me = me({});
    render(page());
    expect(screen.getByText("Secret doctor page")).toBeInTheDocument();
    expect(replace).not.toHaveBeenCalled();
  });

  it("shows nothing while the session is loading", () => {
    session = { me: null, loading: true };
    render(page());
    expect(screen.queryByText("Secret doctor page")).not.toBeInTheDocument();
    expect(replace).not.toHaveBeenCalled();
  });
});

describe("RegisterForm", async () => {
  const { RegisterForm } = await import("@/app/register/register-form");

  it("posts the client sign-up and shows backend field errors next to fields", async () => {
    document.cookie = "csrftoken=t; path=/";
    const fetchMock = vi.fn(
      async () =>
        new Response(JSON.stringify({ date_of_birth: ["MindCare is for adults (18+) for now."] }), {
          status: 400,
        }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<RegisterForm kind="client" />);

    await user.type(screen.getByLabelText("Full name"), "Asha K");
    await user.type(screen.getByLabelText("Email"), "asha@example.test");
    await user.type(screen.getByLabelText("Mobile number"), "9876543210");
    await user.type(screen.getByLabelText("Date of birth"), "2012-01-01");
    await user.selectOptions(screen.getByLabelText("Sex"), "female");
    await user.type(screen.getByLabelText("Password"), "a calm long phrase");
    await user.click(screen.getByLabelText(/terms of use/));
    await user.click(screen.getByLabelText(/privacy policy/));
    await user.click(screen.getByRole("button", { name: "Create account" }));

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/register/client/");
    const body = JSON.parse(init.body as string);
    expect(body).toMatchObject({
      full_name: "Asha K",
      email: "asha@example.test",
      phone: "9876543210",
      date_of_birth: "2012-01-01",
      sex: "female",
      accept_terms: true,
      accept_privacy: true,
    });
    expect(body).not.toHaveProperty("practitioner_type");

    const dob = screen.getByLabelText("Date of birth");
    await waitFor(() => expect(dob).toHaveAttribute("aria-invalid", "true"));
    // The error is linked to the field, so screen readers announce it with the input.
    const errorId = dob.getAttribute("aria-describedby")!.split(" ").at(-1)!;
    expect(document.getElementById(errorId)).toHaveTextContent(
      "MindCare is for adults (18+) for now.",
    );
    expect(replace).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });

  it("sends the practitioner type for doctors and no date of birth", async () => {
    document.cookie = "csrftoken=t; path=/";
    const fetchMock = vi.fn(
      async () =>
        new Response(JSON.stringify({ ...me({ mfa_enrolled: false, mfa_verified: false }) }), {
          status: 201,
        }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<RegisterForm kind="doctor" />);
    await user.selectOptions(screen.getByLabelText("I am a"), "psychiatrist");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    const body = JSON.parse(
      (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1].body as string,
    );
    expect(body.practitioner_type).toBe("psychiatrist");
    expect(body).not.toHaveProperty("date_of_birth");
    expect(body).not.toHaveProperty("sex");
    // New doctors must set up MFA before anything else.
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/mfa/setup"));
    vi.unstubAllGlobals();
  });
});
