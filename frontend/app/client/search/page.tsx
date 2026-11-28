import type { Metadata } from "next";

import { Search } from "./search";

export const metadata: Metadata = { title: "Find a doctor" };

export default function SearchPage() {
  return <Search />;
}
