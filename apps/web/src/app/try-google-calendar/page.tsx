import Link from "next/link";
import { Brand } from "@/components/brand";
import { GoogleTrialDialog } from "@/features/google-trial/dialog";
import "../product.css";

export const metadata = {
  title: "Try a booking in your Google Calendar account | HVACline",
  robots: { index: false, follow: false },
};

export default async function TryGoogleCalendar({
  searchParams,
}: {
  searchParams: Promise<{ approval?: string }>;
}) {
  const { approval } = await searchParams;
  return (
    <div className="product-site">
      <header className="product-header product-container">
        <Brand />
        <Link href="/">Back to HVACline</Link>
      </header>
      <main className="product-main product-container">
        <h1>See it in your own calendar.</h1>
        <p>
          Connect Google Calendar and create one real test appointment. No
          signup required.
        </p>
        <GoogleTrialDialog autoOpen approval={approval} />
      </main>
    </div>
  );
}
