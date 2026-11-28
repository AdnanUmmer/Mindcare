import type { Metadata } from "next";
import Link from "next/link";

import { LegalPage, Points } from "@/components/legal-page";
import { COMPANY } from "@/lib/company";

export const metadata: Metadata = { title: "Terms of use" };

export default function TermsPage() {
  return (
    <LegalPage
      path="/terms"
      title="Terms of use"
      intro={
        <p>
          These terms explain how {COMPANY.brand} works and what we and you agree to when you use
          it. {COMPANY.brand} is run by {COMPANY.legalName} (&ldquo;we&rdquo;). Please read them
          with our{" "}
          <Link href="/privacy-policy" className="font-semibold text-teal-800 underline">
            privacy policy
          </Link>{" "}
          and{" "}
          <Link href="/refund-policy" className="font-semibold text-teal-800 underline">
            cancellation and refund policy
          </Link>
          .
        </p>
      }
      sections={[
        {
          id: "service",
          title: "What MindCare is",
          body: (
            <>
              <p>
                {COMPANY.brand} is an online platform that connects people in India with independent
                mental health professionals (clinical psychologists, psychiatrists and counsellors)
                for pre-booked video and chat sessions.
              </p>
              <p>
                The professionals are not our employees. They are responsible for the care they
                give. We check each professional&apos;s registration and documents before they can
                be booked, and we provide the booking, payment, video, chat and records tools.
              </p>
            </>
          ),
        },
        {
          id: "emergencies",
          title: "Not for emergencies",
          body: (
            <p>
              {COMPANY.brand} is not an emergency service and sessions are only at booked times. If
              you are in danger or thinking about harming yourself, call 112 or Tele-MANAS on 14416
              (free, 24/7), or go to your nearest hospital.
            </p>
          ),
        },
        {
          id: "eligibility",
          title: "Who can use MindCare",
          body: (
            <Points
              items={[
                "You must be 18 or older and in India to book sessions. Sessions for people under 18 aren't available yet.",
                "The details you give us must be true and your own. One account per person.",
                "Professionals must hold the registration their profession requires (RCI for clinical psychologists, NMC or a state medical council for psychiatrists) and keep it valid.",
              ]}
            />
          ),
        },
        {
          id: "account",
          title: "Your account",
          body: (
            <Points
              items={[
                "Keep your password private. Tell us straight away if you think someone else has used your account.",
                "Professionals and administrators must use two-step sign-in. Clients can turn it on in Preferences.",
                "We may suspend an account that breaks these terms, puts others at risk, or is used for fraud.",
              ]}
            />
          ),
        },
        {
          id: "bookings",
          title: "Bookings and payments",
          body: (
            <Points
              items={[
                "Sessions are 50 minutes, by video or chat, and must be booked at least 1 hour ahead.",
                "You pay the professional's listed fee when you book. Payments are processed by Razorpay; we never see your card or UPI details.",
                "A time is held for you for a few minutes while you pay. It is only booked once payment succeeds.",
                "We keep a commission from each fee to run the platform. The rest goes to the professional.",
                <>
                  Cancellations and refunds follow our{" "}
                  <Link href="/refund-policy" className="font-semibold text-teal-800 underline">
                    cancellation and refund policy
                  </Link>
                  .
                </>,
              ]}
            />
          ),
        },
        {
          id: "sessions",
          title: "During sessions",
          body: (
            <Points
              items={[
                "Join from a private place with a stable connection. Video sessions are not recorded by MindCare.",
                "Do not record, screenshot or share a session or chat without the other person's consent.",
                "Be respectful. Abuse, harassment or threats to anyone end the session and may close the account.",
                "Contact details are never shared between clients and professionals. All contact happens inside MindCare; please don't ask for or share phone numbers.",
              ]}
            />
          ),
        },
        {
          id: "reviews",
          title: "Reviews",
          body: (
            <p>
              Clients can review a completed session within 30 days. Reviews are shown as
              &ldquo;Verified client&rdquo; with the month only. We may hide reviews that name
              someone, share health details, or are abusive. We don&apos;t edit what you write.
            </p>
          ),
        },
        {
          id: "professionals",
          title: "For professionals",
          body: (
            <Points
              items={[
                "Your profile, qualifications, fees and availability must be accurate and kept up to date.",
                "You are responsible for your clinical judgement, your notes and following your professional council's code of ethics.",
                "Payouts are made weekly to your linked bank account after a session ends, less the platform commission.",
                "Cancelling confirmed sessions often may lead to a review of your account.",
              ]}
            />
          ),
        },
        {
          id: "liability",
          title: "Our responsibility",
          body: (
            <p>
              We work hard to keep {COMPANY.brand} available and secure, but we can&apos;t promise
              it will never be interrupted. To the extent the law allows, we are not responsible for
              the advice or treatment a professional gives, or for losses that don&apos;t come
              directly from our own failure. Nothing in these terms limits rights you have under
              Indian consumer law.
            </p>
          ),
        },
        {
          id: "changes",
          title: "Changes and contact",
          body: (
            <>
              <p>
                If we change these terms, we&apos;ll show the new version here and ask you to agree
                again where the law requires. These terms are governed by Indian law; courts in{" "}
                {COMPANY.jurisdiction} have jurisdiction.
              </p>
              <p>
                Questions or complaints: see{" "}
                <Link href="/contact" className="font-semibold text-teal-800 underline">
                  Contact us
                </Link>
                , including our grievance officer.
              </p>
            </>
          ),
        },
      ]}
    />
  );
}
