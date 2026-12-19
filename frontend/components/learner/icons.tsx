// Line icons for the learner interface (24px grid, currentColor). No icon dependency needed.
type P = { className?: string };

const base = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
};

export const HomeIcon = ({ className = "h-5 w-5" }: P) => (
  <svg {...base} className={className}>
    <path d="M3.5 10.5 12 4l8.5 6.5" />
    <path d="M5.5 9v10a1 1 0 0 0 1 1H10v-5.5h4V20h3.5a1 1 0 0 0 1-1V9" />
  </svg>
);

export const BookIcon = ({ className = "h-5 w-5" }: P) => (
  <svg {...base} className={className}>
    <path d="M12 6.5C10.2 5.2 7.6 4.6 4 4.8v13.4c3.6-.2 6.2.4 8 1.8 1.8-1.4 4.4-2 8-1.8V4.8c-3.6-.2-6.2.4-8 1.7Z" />
    <path d="M12 6.5V20" />
  </svg>
);

export const LicenceIcon = ({ className = "h-5 w-5" }: P) => (
  <svg {...base} className={className}>
    <rect x="4" y="3.5" width="16" height="17" rx="2.5" />
    <path d="M8 8h8M8 12h8M8 16h5" />
  </svg>
);

export const ProgressIcon = ({ className = "h-5 w-5" }: P) => (
  <svg {...base} className={className}>
    <path d="M5 20v-6M10 20V10M15 20V6M20 20V3" strokeWidth={2.4} />
  </svg>
);

export const WalletIcon = ({ className = "h-5 w-5" }: P) => (
  <svg {...base} className={className}>
    <path d="M4 7.5A2.5 2.5 0 0 1 6.5 5H17v2.5" />
    <rect x="4" y="7.5" width="16" height="12" rx="2.5" />
    <path d="M20 11.5h-3.5a2 2 0 0 0 0 4H20" />
  </svg>
);

export const UserIcon = ({ className = "h-5 w-5" }: P) => (
  <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" className={className}>
    <circle cx="12" cy="8" r="4" />
    <path d="M4 20.5c0-4 3.6-6.5 8-6.5s8 2.5 8 6.5a.5.5 0 0 1-.5.5h-15a.5.5 0 0 1-.5-.5Z" />
  </svg>
);

export const CalendarIcon = ({ className = "h-5 w-5" }: P) => (
  <svg {...base} className={className}>
    <rect x="3.5" y="5" width="17" height="15.5" rx="3" />
    <path d="M3.5 10h17M8 3v4M16 3v4" />
    <path d="M8 13.5h.01M12 13.5h.01M16 13.5h.01M8 17h.01M12 17h.01M16 17h.01" strokeWidth={2.6} />
  </svg>
);

export const ClockIcon = ({ className = "h-5 w-5" }: P) => (
  <svg {...base} className={className}>
    <circle cx="12" cy="12" r="8.5" />
    <path d="M12 7.5V12l3 2" />
  </svg>
);

export const PinIcon = ({ className = "h-5 w-5" }: P) => (
  <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" className={className}>
    <path
      fillRule="evenodd"
      d="M12 2.5a7.5 7.5 0 0 0-7.5 7.5c0 5.2 6.3 10.9 6.9 11.4a.9.9 0 0 0 1.2 0c.6-.5 6.9-6.2 6.9-11.4A7.5 7.5 0 0 0 12 2.5Zm0 10.25a2.75 2.75 0 1 0 0-5.5 2.75 2.75 0 0 0 0 5.5Z"
      clipRule="evenodd"
    />
  </svg>
);

export const SteeringIcon = ({ className = "h-5 w-5" }: P) => (
  <svg {...base} className={className}>
    <circle cx="12" cy="12" r="8.5" />
    <circle cx="12" cy="12" r="2" />
    <path d="M3.8 10.5c2.6-.8 5.3-1.2 8.2-1.2s5.6.4 8.2 1.2M10.3 13.6 8 20M13.7 13.6 16 20" />
  </svg>
);

export const ChevronIcon = ({ dir = "right", className = "h-5 w-5" }: P & { dir?: "left" | "right" | "down" }) => (
  <svg {...base} className={className} strokeWidth={2.2}>
    <path d={dir === "left" ? "m14.5 6-6 6 6 6" : dir === "down" ? "m6 9.5 6 6 6-6" : "m9.5 6 6 6-6 6"} />
  </svg>
);
