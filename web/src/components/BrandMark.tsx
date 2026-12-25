export function BrandMark({ className = "h-9 w-9" }: { className?: string }) {
  return (
    <img
      src="/brand-icon.png"
      alt="MedDeID-VN"
      width={64}
      height={64}
      decoding="async"
      className={`${className} shrink-0 rounded-[22%] object-cover drop-shadow-[0_4px_10px_rgba(20,61,43,0.22)]`}
    />
  );
}
