import { LoadingScreen } from "@/components/loading-screen";

/** Shown by Next.js while any page is still loading (slow connections, cold starts). */
export default function Loading() {
  return <LoadingScreen />;
}
