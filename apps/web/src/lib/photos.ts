import credits from "./photoCredits.json";

export type PhotoName = keyof typeof credits;
export const PHOTO_CREDITS = credits;
export const photo = (name: PhotoName) => `/assets/photos/${name}.webp`;
export const hasPhoto = (name: string): name is PhotoName => name in credits;

/** Aisle artwork supplied by the site owner; an aisle without one uses a credited photo. */
const AISLE_ART = new Set(["bakery", "beverages", "biscuits", "breakfast", "chocolates-sweets", "dairy", "fruits-nuts", "health", "noodles-pasta", "snacks", "spices", "spreads-sauces", "staples"]);
export const aisleImage = (slug: string) => (AISLE_ART.has(slug) ? `/assets/aisles/${slug}.webp` : hasPhoto(slug) ? photo(slug) : null);
