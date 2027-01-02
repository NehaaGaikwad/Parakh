import type { ReactNode } from "react";

const SHAPES: Record<string, ReactNode> = {
  apple: <path d="M12 8c-2-2-7-2-7 4 0 5 3 9 5 9 1 0 1-.6 2-.6s1 .6 2 .6c2 0 5-4 5-9 0-6-5-6-7-4Zm0 0c0-2 1-4 3-5" />,
  leaf: <path d="M5 19C4 10 9 4 20 4c0 11-6 16-15 15Zm0 0L15 9" />,
  carrot: <path d="M4 21c2-7 5-11 9-13 2 0 4 2 3 4-2 4-6 7-12 9Zm11-13c0-3 1-5 3-5m-2 6c2-2 4-2 5-1M8 15l2 1m1-5 2 2" />,
  wheat: <path d="M12 22V7m0 0c-2-1-2-3 0-5 2 2 2 4 0 5Zm0 5c-3 0-5-2-5-4 3 0 5 2 5 4Zm0 0c3 0 5-2 5-4-3 0-5 2-5 4Zm0 5c-3 0-5-2-5-4 3 0 5 2 5 4Zm0 0c3 0 5-2 5-4-3 0-5 2-5 4Z" />,
  citrus: <path d="M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 3a6 6 0 1 0 0 12 6 6 0 0 0 0-12Zm0 0v12M6 12h12M8 8l8 8m0-8-8 8" />,
  chilli: <path d="M16 7c3 7-3 13-12 13 5-3 6-6 7-10 1-3 3-4 5-3Zm0 0c0-2 1-3 3-3" />,
  bowl: <path d="M3 11h18c0 5-4 8-9 8s-9-3-9-8Zm6 10h6M9 8c-1-2 1-3 0-5m6 5c-1-2 1-3 0-5" />,
};

/** [shape, left %, top %, size px, turn deg] */
const SPOTS: [keyof typeof SHAPES, number, number, number, number][] = [
  ["leaf", 2, 16, 46, -20], ["apple", 93, 12, 42, 12], ["wheat", 7, 44, 54, 18], ["citrus", 95, 38, 50, 0],
  ["carrot", 3, 74, 48, -8], ["chilli", 91, 66, 44, 20], ["bowl", 15, 89, 52, -10], ["leaf", 82, 90, 40, 35],
  ["apple", 27, 27, 30, -14], ["citrus", 70, 22, 28, 0], ["wheat", 62, 78, 36, -24], ["chilli", 38, 62, 28, -30],
  ["carrot", 76, 52, 32, 14], ["bowl", 46, 12, 30, 8],
];

/** Decoration only: a few faint food drawings behind every page. */
export function FoodBackdrop() {
  return (
    <div className="food-backdrop" aria-hidden="true">
      {SPOTS.map(([shape, left, top, size, turn], index) => (
        <svg key={index} viewBox="0 0 24 24" width={size} height={size} style={{ left: `${left}%`, top: `${top}%`, rotate: `${turn}deg` }}>
          {SHAPES[shape]}
        </svg>
      ))}
    </div>
  );
}
