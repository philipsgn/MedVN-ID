export function BrandMark({ className = "h-10 w-10" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      aria-hidden="true"
      className={`${className} shrink-0 drop-shadow-[0_4px_10px_rgba(20,61,43,0.22)]`}
    >
      <defs>
        <linearGradient id="bmPine" x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#1E563D" />
          <stop offset="100%" stopColor="#0F2E20" />
        </linearGradient>
        <linearGradient id="bmGold" x1="12" y1="10" x2="52" y2="54" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#F2D794" />
          <stop offset="100%" stopColor="#C89B3C" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="16" fill="url(#bmPine)" />
      <rect
        x="3"
        y="3"
        width="58"
        height="58"
        rx="13.5"
        stroke="url(#bmGold)"
        strokeOpacity="0.48"
        strokeWidth="1.5"
      />
      {/* DICOM scan-frame corner brackets */}
      <path
        d="M16 24V18C16 16.9 16.9 16 18 16H24"
        stroke="#E5C170"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <path
        d="M40 16H46C47.1 16 48 16.9 48 18V24"
        stroke="#E5C170"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <path
        d="M48 40V46C48 47.1 47.1 48 46 48H40"
        stroke="#E5C170"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <path
        d="M24 48H18C16.9 48 16 47.1 16 46V40"
        stroke="#E5C170"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      {/* Privacy shield + medical cross */}
      <path
        d="M32 20L42 24.2V31.5C42 38.1 37.7 42.9 32 45C26.3 42.9 22 38.1 22 31.5V24.2L32 20Z"
        fill="#FAF7F2"
        fillOpacity="0.14"
        stroke="#FAF7F2"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <path
        d="M32 26.8V37.2M26.8 32H37.2"
        stroke="#FAF7F2"
        strokeWidth="2.8"
        strokeLinecap="round"
      />
      {/* Refined Cranberry corner seal */}
      <circle cx="48" cy="16" r="5" fill="#9E1B32" stroke="#FAF7F2" strokeWidth="1.8" />
    </svg>
  );
}
