import type { CSSProperties } from "react";

interface SnowfallLayerProps {
  enabled: boolean;
}

const FLAKES = [
  { left: "4%", size: 11, dur: "19s", delay: "-3s", drift: "18px", opacity: 0.48, tone: "#C89B3C" },
  { left: "11%", size: 8, dur: "15s", delay: "-8s", drift: "-14px", opacity: 0.55, tone: "#143D2B" },
  { left: "19%", size: 10, dur: "22s", delay: "-12s", drift: "22px", opacity: 0.35, tone: "#C89B3C" },
  { left: "27%", size: 7, dur: "17s", delay: "-1s", drift: "-10px", opacity: 0.42, tone: "#9E1B32" },
  { left: "35%", size: 12, dur: "24s", delay: "-15s", drift: "16px", opacity: 0.32, tone: "#C89B3C" },
  { left: "46%", size: 8, dur: "18s", delay: "-5s", drift: "-20px", opacity: 0.36, tone: "#143D2B" },
  { left: "58%", size: 9, dur: "20s", delay: "-9s", drift: "14px", opacity: 0.44, tone: "#C89B3C" },
  { left: "67%", size: 7, dur: "16s", delay: "-14s", drift: "-16px", opacity: 0.38, tone: "#9E1B32" },
  { left: "75%", size: 11, dur: "21s", delay: "-4s", drift: "20px", opacity: 0.34, tone: "#C89B3C" },
  { left: "84%", size: 8, dur: "19s", delay: "-11s", drift: "-12px", opacity: 0.42, tone: "#143D2B" },
  { left: "92%", size: 10, dur: "23s", delay: "-7s", drift: "15px", opacity: 0.4, tone: "#C89B3C" },
  { left: "97%", size: 6, dur: "14s", delay: "-2s", drift: "-10px", opacity: 0.45, tone: "#9E1B32" },
];

export function SnowfallLayer({ enabled }: SnowfallLayerProps) {
  if (!enabled) {
    return null;
  }

  return (
    <div className="nw-snow-root pointer-events-none" aria-hidden="true">
      {FLAKES.map((flake, idx) => {
        const style = {
          left: flake.left,
          width: `${flake.size}px`,
          height: `${flake.size}px`,
          "--flake-dur": flake.dur,
          "--flake-delay": flake.delay,
          "--flake-drift": flake.drift,
          "--flake-opacity": flake.opacity,
        } as CSSProperties;
        return (
          <svg
            key={idx}
            viewBox="0 0 24 24"
            fill="none"
            stroke={flake.tone}
            strokeWidth="1.6"
            strokeLinecap="round"
            className="nw-flake"
            style={style}
          >
            <path d="M12 2v20M2 12h20M4.93 4.93l14.14 14.14M19.07 4.93L4.93 19.07" />
          </svg>
        );
      })}
    </div>
  );
}
