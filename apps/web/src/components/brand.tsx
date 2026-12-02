export function BrandMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 64 64"
      className={className}
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      {/* scoop bowl (ciduk) */}
      <path d="M12 34A20 20 0 0 0 52 34" stroke="currentColor" strokeWidth="5" strokeLinecap="round" />
      {/* scoop handle */}
      <path d="M52 34L58 20" stroke="currentColor" strokeWidth="5" strokeLinecap="round" />
      {/* caught star (dewa) */}
      <path
        d="M32 24L35.2 34.8L46 38L35.2 41.2L32 52L28.8 41.2L18 38L28.8 34.8Z"
        fill="#e0322a"
      />
    </svg>
  );
}

export function BrandLockup({ className, markClassName }: { className?: string; markClassName?: string }) {
  return (
    <span className={`inline-flex items-center gap-2.5 ${className ?? ""}`}>
      <BrandMark className={markClassName ?? "h-6 w-6"} />
      <span className="font-display text-lg font-bold tracking-tight">CidukDewa</span>
    </span>
  );
}
