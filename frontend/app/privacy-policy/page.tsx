import type { Metadata } from "next";
import Link from "next/link";

import { LegalPage, Points } from "@/components/legal-page";
import { COMPANY } from "@/lib/company";

export const metadata: Metadata = { title: "Privacy policy" };

export default function PrivacyPolicyPage() {
  return (
    <LegalPage
      path="/privacy-policy"
      title="Privacy policy"
      intro={
        <p>
          Talking about your mental health takes trust. This policy explains, in plain words, what{" "}
          {COMPANY.brand} collects, why, who can see it, and the rights you have under India&apos;s
          Digital Personal Data Protection Act, 2023.
        </p>
      }
      sections={[
        {
          id: "short",
          title: "The short version",
          body: (
            <Points
              items={[
                "Your doctor never sees your phone number or email.",
                "Session notes and chat are encrypted. Only your doctor can read their notes. Our staff can't open notes or chat.",
                "Your data is stored in India.",
                "We don't sell your data, and we don't use advertising or tracking cookies.",
                <>
                  You can get a copy of your data, correct it, or delete your account at any time
                  from{" "}
                  <Link href="/privacy" className="font-semibold text-teal-800 underline">
                    Your data
                  </Link>
                  .
                </>,
              ]}
            />
          ),
        },
        {
          id: "collect",
          title: "What we collect",
          body: (
            <Points
              items={[
                "Account details: your name, the name you'd like doctors to see, email, mobile number, date of birth, and a scrambled (hashed) password.",
                "Preferences: session languages, preferred doctor gender, and your chosen doctor.",
                "Bookings and payments: times, doctors, fees, refunds and payment references. Card and UPI details stay with Razorpay.",
                "Sessions: chat messages and your doctor's private notes, both encrypted. Video calls are not recorded.",
                "Reviews you choose to write.",
                "Security records: sign-ins and important actions, kept to protect accounts. They contain IDs, never notes or chat.",
                "For professionals: registration details and verification documents, stored encrypted.",
              ]}
            />
          ),
        },
        {
          id: "why",
          title: "Why we use it",
          body: (
            <Points
              items={[
                "To run your account, match you with doctors who speak your language, take bookings and payments, and hold sessions.",
                "To send booking confirmations and reminders by email or SMS. These contain only the time and a link, never your name or anything about your health.",
                "To keep MindCare safe: verifying professionals, preventing fraud, and investigating misuse.",
                "To meet legal duties, such as tax records and responding to lawful requests.",
              ]}
            />
          ),
        },
        {
          id: "who",
          title: "Who can see what",
          body: (
            <Points
              items={[
                "Your doctor: the name you chose to show, your booking details, your chat, and their own notes. Never your contact details.",
                "MindCare staff: account and booking details needed to help you. They cannot read notes or chat; our systems refuse them, not just our rules.",
                'Service providers who process data for us: Razorpay (payments), 100ms (video, India region), our email and SMS providers (reminders), and our hosting provider in India. Doctors may connect Google Calendar, which receives only the word "Session" and the time.',
                "Authorities, only when Indian law requires it.",
              ]}
            />
          ),
        },
        {
          id: "security",
          title: "How we protect it",
          body: (
            <Points
              items={[
                "Encryption of contact details, documents, notes and chat, with separate keys our staff can't use to read clinical content.",
                "Two-step sign-in for professionals and staff, rate limits on sign-in, and automatic sign-out.",
                "An unchangeable audit log of every staff action that touches personal data.",
                "If a breach ever affects you, we'll tell you and the Data Protection Board as the law requires.",
              ]}
            />
          ),
        },
        {
          id: "keep",
          title: "How long we keep it",
          body: (
            <Points
              items={[
                "While your account is open, we keep what's needed to provide the service.",
                "If you delete your account, your personal details are removed straight away. Session notes and chat are kept, locked, for 3 years in case they are needed for your care or a legal claim, then permanently destroyed.",
                "Payment records are kept as long as tax law requires.",
                "A copy of your data that you download is available for 7 days, then deleted.",
              ]}
            />
          ),
        },
        {
          id: "rights",
          title: "Your rights",
          body: (
            <>
              <p>Under the DPDP Act you can:</p>
              <Points
                items={[
                  "get a summary and copy of your personal data,",
                  "ask us to correct or complete it,",
                  "ask us to erase it (delete your account),",
                  "withdraw consent (this works like deleting your account, because we can't run sessions without it),",
                  "name someone to use these rights for you if you die or can't act yourself,",
                  "complain to our grievance officer, and then to the Data Protection Board of India.",
                ]}
              />
              <p>
                Use{" "}
                <Link href="/privacy" className="font-semibold text-teal-800 underline">
                  Your data
                </Link>{" "}
                when signed in, or write to our grievance officer (details on{" "}
                <Link href="/contact" className="font-semibold text-teal-800 underline">
                  Contact us
                </Link>
                ). We reply within {COMPANY.grievanceOfficer.responseDays} days.
              </p>
            </>
          ),
        },
        {
          id: "cookies",
          title: "Cookies",
          body: (
            <p>
              We use only the cookies the site needs to work: one that keeps you signed in and one
              that protects forms from forgery. No advertising, analytics or tracking cookies.
            </p>
          ),
        },
        {
          id: "children",
          title: "Children",
          body: (
            <p>
              {COMPANY.brand} is for adults (18 and over). We don&apos;t knowingly create accounts
              for children.
            </p>
          ),
        },
      ]}
    />
  );
}
