import { CrisisBanner } from "@/components/crisis";
import { ButtonLink } from "@/components/ui";

export default function Home() {
  return (
    <div className="space-y-12">
      <section className="space-y-5 pt-4">
        <h1 className="max-w-2xl text-3xl font-semibold tracking-tight text-navy-900 sm:text-4xl">
          Talk to someone who understands you, in your language.
        </h1>
        <p className="max-w-xl text-lg text-navy-600">
          Book a video or chat session with a verified psychologist, counsellor or psychiatrist.
          Every doctor on MindCare is checked by our team before they can see clients.
        </p>
        <div className="flex flex-wrap gap-3">
          <ButtonLink href="/register/client">Find a doctor</ButtonLink>
          <ButtonLink href="/register/doctor" variant="secondary">
            Join as a doctor
          </ButtonLink>
        </div>
      </section>

      <section className="grid gap-6 sm:grid-cols-3">
        {[
          ["Your language", "Only doctors who can hold the session in a language you choose."],
          ["Verified doctors", "We check every registration and degree before approval."],
          ["Private by design", "Your contact details are never shared with your doctor."],
        ].map(([title, body]) => (
          <div key={title} className="rounded-2xl border border-line bg-white p-5">
            <h2 className="font-semibold text-navy-900">{title}</h2>
            <p className="mt-1 text-sm text-navy-600">{body}</p>
          </div>
        ))}
      </section>

      <CrisisBanner />
    </div>
  );
}
