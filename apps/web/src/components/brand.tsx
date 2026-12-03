export function BrandMark({ className }: { className?: string }) {
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src="/brand/logo.png"
      alt="CidukDewa"
      draggable={false}
      className={`object-contain ${className ?? ""}`}
    />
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
