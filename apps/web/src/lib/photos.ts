import credits from "./photoCredits.json";

export type PhotoName = keyof typeof credits;
export const PHOTO_CREDITS = credits;
export const photo = (name: PhotoName) => `/assets/photos/${name}.webp`;
export const hasPhoto = (name: string): name is PhotoName => name in credits;
