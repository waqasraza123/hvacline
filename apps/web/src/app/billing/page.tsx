import Link from "next/link";
import { Brand } from "@/components/brand";
import { AccountAvatar } from "@/components/account-avatar";
import { ThemeToggle } from "@/components/theme-toggle";
import { BillingDashboard } from "@/features/billing/dashboard";
import { GuestCheckout } from "@/features/billing/guest-checkout";
import { currentCustomer } from "@/features/customer/server";
import "../product.css";

export const metadata = { title: "Stripe test checkout and maintenance packages" };

export default async function BillingPage({
  searchParams,
}: {
  searchParams: Promise<{ guest?: string }>;
}) {
  const guest = (await searchParams).guest === "1";
  const customer = guest
    ? { status: "anonymous" as const }
    : await currentCustomer();
  return (
    <div className="product-site">
      <header className="product-header product-container">
        <Brand />
        <nav className="product-nav" aria-label="Account navigation">
          <Link href="/book">My appointments</Link>
          <Link href="/pricing">Packages</Link>
          <Link href="/billing?guest=1">Test checkout</Link>
          {customer.status === "authenticated" && (
            <Link href="/billing">My package</Link>
          )}
        </nav>
        <div className="product-page-actions">
          <ThemeToggle />
          {customer.status === "authenticated" && (
            <AccountAvatar fullName={customer.user.full_name} />
          )}
          <Link className="product-button button-small" href="/book">
            Book a visit ↗
          </Link>
        </div>
      </header>
      {customer.status === "authenticated" && !guest ? (
        <BillingDashboard accountId={customer.user.id} />
      ) : (
        <GuestCheckout />
      )}
    </div>
  );
}
