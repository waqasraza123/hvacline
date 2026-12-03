import Link from "next/link";
import { redirect } from "next/navigation";
import { Brand } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { PasskeySettings } from "@/features/customer/passkey-settings";
import { currentCustomer } from "@/features/customer/server";
import "../../product.css";

export const metadata = { title: "Sign-in passkeys" };

export default async function SecurityPage() {
  const customer = await currentCustomer();
  if (customer.status === "anonymous") redirect("/login");
  return (
    <div className="customer-shell">
      <header className="product-header product-container">
        <Brand />
        <ThemeToggle />
        <Link className="product-text-link" href="/book">
          Back to booking
        </Link>
      </header>
      <main className="customer-main product-container">
        {customer.status === "authenticated" ? (
          <PasskeySettings />
        ) : (
          <p role="alert">
            Your account is temporarily unavailable. Please try again shortly.
          </p>
        )}
      </main>
    </div>
  );
}
