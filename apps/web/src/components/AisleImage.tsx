import { useState } from "react";

/** Decorative: the card's text names the aisle. A missing file leaves the plain backdrop. */
export function AisleImage({ src }: { src: string | null }) {
  const [broken, setBroken] = useState(false);
  return <span className="aisle-photo">{src && !broken && <img src={src} alt="" loading="lazy" decoding="async" onError={() => setBroken(true)} />}</span>;
}
