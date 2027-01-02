import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, type RetentionPolicy } from "../api/client";
import { CONTACT_EMAIL } from "../lib/contact";

function InfoPage({ title, draft = false, children }: { title: string; draft?: boolean; children: ReactNode }) {
  return (
    <article className="info-page">
      <div className="page-head">
        <span className="eyebrow">Parakh</span>
        <h1>{title}</h1>
        {draft && <p className="notice">Draft. It describes how the app behaves today and has not had legal review.</p>}
      </div>
      {children}
    </article>
  );
}

const External = ({ href, children }: { href: string; children: ReactNode }) => <a href={href} target="_blank" rel="noreferrer">{children}</a>;

export function AboutPage() {
  return (
    <InfoPage title="About Parakh">
      <p>Parakh helps you read packaged food sold in India, choose better, and plan what you eat. Every product record says where it came from.</p>
      <p>You can search products or scan a barcode or label, see what to watch in them, find better food choices, compare and save them, follow a diet plan with reminders and progress, and read daily food news and label guides.</p>
      <p>The catalogue is community data. Some records are incomplete or out of date, and most have not been checked against the pack. Parakh gives no overall health score and is not medical advice. No doctor or dietitian has reviewed the diet plans or food suggestions.</p>
      <p><Link to="/methodology">Read about our sources and methods</Link></p>
      {CONTACT_EMAIL && <p>Feedback and corrections: <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a></p>}
    </InfoPage>
  );
}

export function MethodologyPage() {
  return (
    <InfoPage title="Data sources and methodology">
      <h2>Product records</h2>
      <p>Product data © <External href="https://world.openfoodfacts.org">Open Food Facts</External> contributors, under the <External href="https://opendatacommons.org/licenses/odbl/1-0/">Open Database License (ODbL) 1.0</External>. Each product page names its source, links to the original record and gives the retrieval date.</p>
      <h2>Product photos</h2>
      <p>Photos are supplied by Open Food Facts contributors under <External href="https://creativecommons.org/licenses/by-sa/3.0/">CC BY-SA 3.0</External>. The contributors of each photo are listed on the original record linked from the product page. Packaging artwork and brand marks belong to their owners. Parakh resizes photos to fit the screen and does not otherwise change them.</p>
      <h2>Guide photos</h2>
      <p>Each photo used in our label guides is credited with its author and licence on the <Link to="/insights">Insights page</Link>.</p>
      <h2>Health information</h2>
      <p>Daily values are FSSAI’s. “High” and “Medium” follow <External href="https://www.gov.uk/government/publications/front-of-pack-nutrition-labelling-guidance">UK front-of-pack bands</External>, which are not Indian law. Missing values are shown as missing, never as zero.</p>
      <h2>Better food choices</h2>
      <p>We look at what a product is medium or high in (sugars, salt, fat, saturated fat) and whether it is low in fibre, and at what the food is used for. Substitutes can be another kind of food: a quick meal for instant noodles, water for a soft drink. A substitute must improve at least one of those points without a large disadvantage, and trade-offs are listed. There is no health score. Suggestions are chosen to share the eating experience (sweet, crunchy, warm, cold) and to differ from one another, so you can set your diet and ask for other ideas.</p>
      <p>Packaged products are compared per 100 g or 100 ml, using community records from Open Food Facts. Unpackaged foods and simple meals are compared serving for serving, using <External href="https://fdc.nal.usda.gov/">USDA FoodData Central</External> values; a meal is the sum of its stated ingredients, including the salt, oil and sugar listed. Foods we have no reliable figures for are shown as ideas only. These suggestions have not been reviewed by a dietitian.</p>
      <h2>Diet plan</h2>
      <p>Meals are put together by rules from home-style Indian dishes: roti or rice with dal, sabzi and a side for lunch and dinner, and regional breakfasts and snacks. Your diet, allergies, conditions, region and tastes decide what is chosen, and recent dishes are held back. Nutrition is calculated from USDA ingredient values, so it is an estimate. No doctor or dietitian has reviewed these plans.</p>
      <ul>
        <li><b>Energy:</b> <External href="https://www.nin.res.in/rdabook/brief_note.pdf">ICMR-NIN 2020</External> figures per kilogram of body weight, adjusted for your goal.</li>
        <li><b>Protein:</b> 0.83 g per kg (ICMR-NIN), or 1.4 g per kg when building muscle (<External href="https://pubmed.ncbi.nlm.nih.gov/26920240/">sports nutrition position statement, 2016</External>).</li>
        <li><b>Limits:</b> <External href="https://www.who.int/news-room/fact-sheets/detail/healthy-diet">World Health Organization</External> figures for fats and free sugars, and under 2000 mg of sodium a day. Recipes are planned with half the usual salt.</li>
        <li><b>Food groups:</b> ICMR-NIN’s “My Plate for the Day”.</li>
        <li><b>Conditions:</b> diabetes, high blood pressure, high cholesterol or heart disease, fatty liver (<External href="https://www.niddk.nih.gov/health-information/liver-disease/nafld-nash/eating-diet-nutrition">US NIDDK</External>), pregnancy (<External href="https://www.nhs.uk/pregnancy/keeping-well/foods-to-avoid/">NHS food safety</External>, ICMR-NIN energy and protein) and breastfeeding.</li>
        <li><b>Not planned:</b> under-18s, kidney disease, cirrhosis, eating disorders, serious digestive or other conditions. You can still add your own meals and get reminders.</li>
      </ul>
      <h2>Reminders</h2>
      <p>Reminders appear in the app, and as browser notifications if you turn them on. A meal can be marked done only once its time has come.</p>
      <h2>Aisles</h2>
      <p>Products are sorted into aisles by keywords in their category and name. This is for browsing only; some products are unsorted or may sit in the wrong aisle.</p>
      <h2>News</h2>
      <p>Headlines come from the public feeds of the World Health Organization, The Indian Express, The Hindu and Mint. The topic tag is chosen automatically from the headline. Parakh does not verify the stories, and they are not used as evidence on product pages.</p>
    </InfoPage>
  );
}

export function PrivacyPage() {
  const [policy, setPolicy] = useState<RetentionPolicy | null>(null);
  useEffect(() => { api.retentionPolicy().then(setPolicy).catch(() => setPolicy(null)); }, []);
  return (
    <InfoPage title="Privacy policy" draft>
      <h2>Without an account</h2>
      <p>You can search and read products. Your recently viewed and saved lists are kept in this browser only. Clearing site data removes them.</p>
      <h2>With an account</h2>
      <p>We store your email address, a one-way hash of your password, your sessions, saved products, history, and the label photos, scans and corrections you create. A cookie keeps you signed in.</p>
      <h2>Diet plan and reminders</h2>
      <p>If you use the diet plan, we store what you enter, including age, height, weight, food preferences, allergies and any medical condition you tick, with your meals, reminder settings and what you marked done. We ask for your consent first. If you turn on notifications, we store your browser’s push address, and reminders travel through your browser maker’s push service. "Delete my diet data" or deleting your account removes all of this.</p>
      <h2>Camera and photos</h2>
      <p>The barcode camera reads the code in your browser; video is not uploaded. A label photo you choose to analyse is sent to the Parakh server, which reads it and removes metadata such as location from the stored copy.</p>
      <h2>Other services</h2>
      <p>Product photos load directly from Open Food Facts, so that service receives your IP address and browser details. A search with few local matches is forwarded by our server to Open Food Facts. News links open the publisher’s own site.</p>
      <h2>How long we keep things</h2>
      {policy ? (
        <ul>
          <li>Label photos: {policy.original_images_days} days.</li>
          <li>Unfinished scans with no extraction: {policy.abandoned_scans_hours} hours.</li>
          <li>Extracted text and corrections: {policy.ocr_text_and_corrections}.</li>
          <li>Security audit records: {policy.audit_events_days} days.</li>
        </ul>
      ) : <p>The current retention periods could not be loaded.</p>}
      <p>These periods are provisional. See <Link to="/account-deletion">how to delete your account</Link>.</p>
    </InfoPage>
  );
}

export function TermsPage() {
  return (
    <InfoPage title="Terms of use" draft>
      <h2>Information, not advice</h2>
      <p>Parakh shows label information, food suggestions and diet plans for general awareness. None of it is medical or dietary advice, and no doctor or dietitian has reviewed it. Check the pack before relying on anything, especially for allergies. Do not rely on reminders for medicine or urgent care.</p>
      <h2>Accuracy</h2>
      <p>Records come from community sources and automated reading of photos. They may be wrong, incomplete or out of date.</p>
      <h2>Your uploads</h2>
      <p>Upload only photos you are entitled to use, and avoid photos containing people or personal information.</p>
      <h2>Third-party material</h2>
      <p>Product data and photos stay under their <Link to="/methodology">own licences</Link>. Brand names and packaging belong to their owners. Parakh is not affiliated with the brands shown.</p>
    </InfoPage>
  );
}

export function AccountDeletionPage() {
  return (
    <InfoPage title="Deleting your account">
      <ol>
        <li>Sign in.</li>
        <li>Open <Link to="/account">Account &amp; privacy</Link>, also in the menu under your initial.</li>
        <li>Enter your password, confirm, and choose “Delete my account”.</li>
      </ol>
      <p>This permanently removes your account, stored label photos, scans, extracted text, corrections, saved products, history, and your diet details, meals and reminders. Shared catalogue entries are not affected. Records a reviewer independently verified may be kept without any link to you. Backups may hold copies until they expire.</p>
      <p>Lists kept in a browser without an account are removed by clearing that browser’s site data.</p>
    </InfoPage>
  );
}
