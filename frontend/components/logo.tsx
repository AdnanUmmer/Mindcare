import Link from "next/link";

/**
 * The MindCare logo: the ribbon-and-leaf mark cut from "mindcare logo.pdf", with the
 * wordmark set as live text in the logo's colours (crisp at any size, readable by
 * screen readers). "Mind" is navy, "Care" runs from the ribbon teal to the leaf green.
 */
export function BrandMark({ size = 36 }: { size?: number }) {
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src="/brand/mark.png"
      alt=""
      width={size}
      height={Math.round(size * 0.55)}
      style={{ width: size, height: "auto" }}
      className="shrink-0"
    />
  );
}

export function Wordmark({ tone = "light" }: { tone?: "light" | "dark" }) {
  return (
    <span className="text-xl font-semibold tracking-tight">
      <span className={tone === "light" ? "text-navy-800" : "text-white"}>Mind</span>
      <span
        className={
          tone === "light"
            ? "bg-gradient-to-r from-teal-500 to-mint-500 bg-clip-text text-transparent"
            : "text-mint-400"
        }
      >
        Care
      </span>
    </span>
  );
}

export function Logo({ tone = "light" }: { tone?: "light" | "dark" }) {
  return (
    <Link href="/" className="flex items-center gap-2" aria-label="MindCare home">
      <BrandMark />
      <Wordmark tone={tone} />
    </Link>
  );
}
