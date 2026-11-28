import type { Metadata } from "next";
import Link from "next/link";

import { LegalPage, Points } from "@/components/legal-page";
import { COMPANY } from "@/lib/company";

export const metadata: Metadata = { title: "Cancellations and refunds" };

const RULES = [
  ["You cancel more than 24 hours before", "Free. Full refund."],
  ["You cancel between 1 and 24 hours before", "Half the fee is kept. Half is refunded."],
  ["You cancel less than 1 hour before, or don't join", "The full fee is kept."],
  ["Your doctor cancels", "Full refund."],
  ["You paid, but the time was taken before payment finished", "Full refund, automatically."],
];

export default function RefundPolicyPage() {
  return (
    <LegalPage
      path="/refund-policy"
      title="Cancellations and refunds"
      intro={
        <p>
          Plans change. Here&apos;s exactly what happens if you need to cancel, so there are no
          surprises. The amount is always shown to you before you confirm a cancellation.
        </p>
      }
      sections={[
        {
          id: "rules",
          title: "Cancellation fees",
          body: (
            <div className="overflow-hidden rounded-2xl border border-line">
              <table className="w-full text-left text-sm">
                <thead className="bg-offwhite text-navy-900">
                  <tr>
                    <th scope="col" className="px-4 py-3 font-semibold">
                      When
                    </th>
                    <th scope="col" className="px-4 py-3 font-semibold">
                      What happens
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {RULES.map(([when, what]) => (
                    <tr key={when}>
                      <td className="px-4 py-3">{when}</td>
                      <td className="px-4 py-3 font-semibold text-navy-900">{what}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ),
        },
        {
          id: "how",
          title: "How to cancel",
          body: (
            <p>
              Go to{" "}
              <Link href="/client/bookings" className="font-semibold text-teal-800 underline">
                My sessions
              </Link>
              , open the session and choose &ldquo;Cancel this session&rdquo;. You&apos;ll see the
              refund before you confirm.
            </p>
          ),
        },
        {
          id: "refunds",
          title: "Getting your money back",
          body: (
            <Points
              items={[
                "Refunds go back to the card, UPI account or bank you paid with, through Razorpay.",
                "We start the refund straight away. Banks usually take 5 to 7 working days to show it.",
                "Refunds are in Indian rupees, for the amount you paid.",
              ]}
            />
          ),
        },
        {
          id: "problems",
          title: "If something went wrong",
          body: (
            <p>
              If a session couldn&apos;t happen because of a technical problem on our side, or you
              think a fee was charged unfairly, contact us within 7 days (see{" "}
              <Link href="/contact" className="font-semibold text-teal-800 underline">
                Contact us
              </Link>
              ). Our team can review and reduce a cancellation fee, and every decision is recorded.
            </p>
          ),
        },
        {
          id: "doctor-cancels",
          title: "If your doctor cancels",
          body: (
            <p>
              You get a full refund and a message from us. You can then book the same doctor, or
              anyone else, at a time that suits you.
            </p>
          ),
        },
        {
          id: "who",
          title: "Who handles payments",
          body: (
            <p>
              Payments and refunds are processed by Razorpay on behalf of {COMPANY.legalName}.
              {COMPANY.brand} never sees or stores your card or UPI details.
            </p>
          ),
        },
      ]}
    />
  );
}
