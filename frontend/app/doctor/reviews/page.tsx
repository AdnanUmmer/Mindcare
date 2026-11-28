import type { Metadata } from "next";

import { MyReviews } from "./my-reviews";

export const metadata: Metadata = { title: "Reviews" };

export default function Page() {
  return <MyReviews />;
}
