export type EvidenceKind = "regulation" | "dietary_recommendation" | "public_health_guidance";

export type EvidenceSource = {
  id: string;
  title: string;
  organization: string;
  kind: EvidenceKind;
  publicationOrVersionDate: string;
  threshold: string | null;
  unit: string | null;
  context: string;
  url: string;
};

export const EVIDENCE_SOURCES: EvidenceSource[] = [
  {
    id: "fssai-labelling-display",
    title: "Food Safety and Standards (Labelling and Display) Regulations",
    organization: "Food Safety and Standards Authority of India",
    kind: "regulation",
    publicationOrVersionDate: "2026-12-04",
    threshold: null,
    unit: null,
    context: "Labelling requirements, including ingredient declarations and nutrition information. This is a regulatory source, not dietary advice.",
    url: "https://fssai.gov.in/docs/food-law/regulations/Comp_Labelling_Display_Version_IX_04_12_2026.pdf",
  },
  {
    id: "who-sodium",
    title: "Sodium reduction",
    organization: "World Health Organization",
    kind: "dietary_recommendation",
    publicationOrVersionDate: "Not stated on source page; accessed 2026-12-19",
    threshold: "less than 2",
    unit: "g sodium per adult per day",
    context: "Population dietary recommendation for adults; it is not a per-product limit and does not make products compliant or non-compliant.",
    url: "https://www.who.int/news-room/fact-sheets/detail/sodium-reduction",
  },
  {
    id: "who-healthy-diet-sugars",
    title: "Healthy diet",
    organization: "World Health Organization",
    kind: "dietary_recommendation",
    publicationOrVersionDate: "Not stated on source page; accessed 2026-12-19",
    threshold: "less than 10",
    unit: "% of total energy from free sugars",
    context: "Population guidance. Total sugar on a product label is not the same as free sugar, so this must not be used to infer added sugar.",
    url: "https://www.who.int/news-room/fact-sheets/detail/healthy-diet",
  },
  {
    id: "icmr-nin-dietary-guidelines",
    title: "Dietary Guidelines for Indians",
    organization: "ICMR–National Institute of Nutrition",
    kind: "public_health_guidance",
    publicationOrVersionDate: "2024",
    threshold: null,
    unit: null,
    context: "India-specific public-health guidance for dietary patterns. It is not a packaged-food regulatory threshold.",
    url: "https://www.nin.res.in/downloads/DietaryGuidelinesforNINwebsite.pdf",
  },
];
