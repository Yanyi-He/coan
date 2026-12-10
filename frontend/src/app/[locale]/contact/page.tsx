import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { ContactForm } from "@/components/contact/ContactForm";
import { PageHead } from "@/components/ui/PageHead";
import { isContactTopic } from "@/lib/contact";
import { getSession } from "@/server/session";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "contact" });
  return { title: t("title"), description: t("description"), alternates: alternates(locale, "/contact") };
}

/**
 * Contact form on white glass over the daylight band, laid out like the volunteer application.
 * The public address appears only when CONTACT_EMAIL is configured (the company inbox is not set
 * up yet), so nothing is hard-coded here.
 */
export default async function ContactPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ topic?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [{ topic }, t, session] = await Promise.all([searchParams, getTranslations("contact"), getSession()]);
  const email = process.env.CONTACT_EMAIL?.trim();
  const user = session?.user;

  return (
    <>
      <PageHead title={t("title")} />
      <section className="daylight apply-field" aria-labelledby="contact-h">
        <div className="l-container apply-layout">
          <div className="apply-intro">
            <h2 id="contact-h" className="t-h1">{t("formTitle")}</h2>
            {email ? (
              <dl className="contact-facts">
                <dt>{t("emailLabel")}</dt>
                <dd><a href={`mailto:${email}`}>{email}</a></dd>
              </dl>
            ) : null}
          </div>
          <div className="apply-sheet glass glass--light">
            <ContactForm
              defaults={user ? { name: user.display_name || user.username, email: user.email } : undefined}
              initialTopic={isContactTopic(topic) ? topic : undefined}
            />
          </div>
        </div>
      </section>
    </>
  );
}
