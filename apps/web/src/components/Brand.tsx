/** The Parakh lockup: bowl mark, Devanagari wordmark and tagline, with a light sweep over the artwork. */
export function Brand() {
  return (
    <span className="brand-lockup">
      <span className="brand-art brand-mark"><img src="/assets/branding/parakh-mark.webp" alt="" width={500} height={496} /></span>
      <span className="brand-text">
        <span className="brand-art brand-word"><img src="/assets/branding/parakh-word.webp" alt="Parakh" width={897} height={373} /></span>
        <small>Know Your Food</small>
      </span>
    </span>
  );
}
