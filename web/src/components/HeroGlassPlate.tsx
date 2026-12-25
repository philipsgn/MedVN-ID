export function HeroGlassPlate() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none select-none absolute inset-y-0 right-0 w-full sm:w-[58%] overflow-hidden"
    >
      {/* Soft internal refractive caustics */}
      <div className="absolute -top-12 right-8 h-56 w-56 rounded-full bg-[#143D2B]/[0.14] blur-3xl" />
      <div className="absolute top-12 right-44 h-48 w-48 rounded-full bg-[#E5C170]/[0.24] blur-3xl" />
      <div className="absolute -bottom-10 right-24 h-44 w-44 rounded-full bg-[#9E1B32]/[0.12] blur-3xl" />

      {/* Layered translucent frosted optical glass panes */}
      <div className="hidden sm:flex items-center justify-end h-full pr-10 lg:pr-14">
        <div className="relative h-48 w-80">
          {/* Back pine-tinted glass sheet */}
          <div className="absolute top-5 right-12 h-36 w-56 rounded-[28px] -rotate-8 bg-[#143D2B]/[0.07] backdrop-blur-md border border-white/75 shadow-[0_1px_0_rgba(255,255,255,0.85)_inset,0_20px_40px_-24px_rgba(20,61,43,0.28)]" />

          {/* Middle champagne-tinted prism sheet */}
          <div className="absolute top-2 right-4 h-40 w-60 rounded-[30px] rotate-4 bg-gradient-to-br from-white/55 via-[#FBF5E6]/30 to-[#E5C170]/[0.12] backdrop-blur-xl border border-white/90 shadow-[0_1px_0_rgba(255,255,255,0.96)_inset,0_24px_50px_-28px_rgba(200,155,60,0.34)]" />

          {/* Front clear optical lens pane with DICOM reticle */}
          <div className="absolute top-8 right-10 h-32 w-52 rounded-[26px] rotate-12 bg-white/42 backdrop-blur-2xl border border-white/95 shadow-[0_1px_0_rgba(255,255,255,1)_inset,0_-1px_0_rgba(158,27,50,0.12)_inset,0_20px_44px_-22px_rgba(20,28,24,0.18)] flex items-center justify-center">
            <svg
              viewBox="0 0 120 76"
              fill="none"
              className="w-28 h-20 opacity-75"
            >
              <path
                d="M16 26V16C16 12.7 18.7 10 22 10H34"
                stroke="#143D2B"
                strokeWidth="1.4"
                strokeLinecap="round"
                strokeOpacity="0.6"
              />
              <path
                d="M86 10H98C101.3 10 104 12.7 104 16V26"
                stroke="#C89B3C"
                strokeWidth="1.4"
                strokeLinecap="round"
                strokeOpacity="0.8"
              />
              <path
                d="M104 50V60C104 63.3 101.3 66 98 66H86"
                stroke="#143D2B"
                strokeWidth="1.4"
                strokeLinecap="round"
                strokeOpacity="0.5"
              />
              <path
                d="M34 66H22C18.7 66 16 63.3 16 60V50"
                stroke="#9E1B32"
                strokeWidth="1.4"
                strokeLinecap="round"
                strokeOpacity="0.45"
              />
              <circle
                cx="60"
                cy="38"
                r="14"
                stroke="#143D2B"
                strokeWidth="1.1"
                strokeOpacity="0.35"
              />
              <path
                d="M60 28V48M50 38H70"
                stroke="#143D2B"
                strokeWidth="1.3"
                strokeLinecap="round"
                strokeOpacity="0.45"
              />
            </svg>
          </div>

          {/* Whisper crystal rim highlight */}
          <div className="absolute -top-1 right-24 h-2 w-2 rounded-full bg-[#E5C170]/85 shadow-[0_0_12px_4px_rgba(229,193,112,0.45)]" />
          <div className="absolute bottom-3 right-8 h-1.5 w-1.5 rounded-full bg-[#9E1B32]/55 shadow-[0_0_10px_3px_rgba(158,27,50,0.28)]" />
        </div>
      </div>
    </div>
  );
}
