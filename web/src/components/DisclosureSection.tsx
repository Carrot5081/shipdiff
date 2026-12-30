import { useEffect, useState, type ReactNode } from 'react';
import { ChevronDown } from 'lucide-react';

interface DisclosureSectionProps {
  title: string;
  subtitle?: string;
  badge?: string;
  defaultOpen?: boolean;
  forceOpen?: boolean;
  children: ReactNode;
  className?: string;
}

export function DisclosureSection({
  title,
  subtitle,
  badge,
  defaultOpen = false,
  forceOpen = false,
  children,
  className = '',
}: DisclosureSectionProps) {
  const [open, setOpen] = useState(defaultOpen || forceOpen);

  useEffect(() => {
    if (forceOpen) {
      setOpen(true);
    } else if (!defaultOpen) {
      setOpen(false);
    }
  }, [forceOpen, defaultOpen]);

  return (
    <section
      className={`overflow-hidden rounded-[22px] bg-[var(--apple-surface)] shadow-[var(--apple-shadow-card)] ${className}`}
    >
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left transition-colors hover:bg-[var(--apple-surface-subtle)]/60 sm:px-7 sm:py-5"
      >
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <h3 className="text-[15px] font-semibold tracking-tight text-[var(--apple-ink-1)]">
              {title}
            </h3>
            {badge && (
              <span className="inline-flex items-center rounded-full bg-[var(--apple-surface-subtle)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--apple-ink-2)] tabular-nums">
                {badge}
              </span>
            )}
          </div>
          {subtitle && (
            <p className="mt-1 text-[13px] leading-relaxed text-[var(--apple-ink-2)]">
              {subtitle}
            </p>
          )}
        </div>
        <span
          className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--apple-surface-subtle)] text-[var(--apple-ink-2)] transition-transform duration-200 ${
            open ? 'rotate-180' : ''
          }`}
        >
          <ChevronDown className="h-4 w-4" />
        </span>
      </button>

      {open && (
        <div className="border-t border-[var(--apple-hairline)] px-5 pb-6 pt-5 sm:px-7">
          {children}
        </div>
      )}
    </section>
  );
}
