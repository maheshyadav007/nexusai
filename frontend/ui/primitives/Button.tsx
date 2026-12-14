import NextLink from "next/link";
import type { ButtonHTMLAttributes, ComponentProps, ReactNode, Ref } from "react";
import { Icon } from "@/ui/icons";

const VARIANTS = {
  primary: "bg-accent-fill text-accent-fillOn hover:bg-accent-fillHover",
  secondary: "border border-line-subtle bg-surface-raised text-ink-primary hover:bg-hover",
  quiet: "text-ink-secondary hover:bg-hover hover:text-ink-primary",
  danger: "border border-status-danger text-status-danger hover:bg-hover",
  // Anything an agent does for the person.
  ai: "ai-glow relative text-ink-primary",
} as const;

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: keyof typeof VARIANTS;
  loading?: boolean;
  /** Kept for callers; model activity is shown in GenerationSurface, separately from request loading. */
  thinking?: boolean;
  children: ReactNode;
  /** Other labels this button switches between, so it keeps the widest one's size and doesn't move. */
  sizedFor?: readonly string[];
  /** control: the theme's one control height, so it lines up with fields and tabs on its row.
   *  inline: as tall as the text around it, for an action inside a line ("Undo", "Try again"). */
  size?: keyof typeof SIZES;
  ref?: Ref<HTMLButtonElement>;
}

const SIZES = { control: "h-control px-3", inline: "px-2 py-px" } as const;

export function Button({ variant = "secondary", size = "control", loading = false, thinking: _thinking = false, disabled, className = "", children, sizedFor, ...props }: ButtonProps) {
  return (
    <button
      type="button"
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`focus-ring press inline-flex shrink-0 items-center justify-center gap-2 rounded-md text-md font-medium disabled:cursor-not-allowed disabled:opacity-60 ${SIZES[size]} ${VARIANTS[variant]} ${className}`}
      {...props}
    >
      {loading ? <Icon name="loading" className="h-4 w-4 shrink-0 animate-spin motion-reduce:animate-none" /> : null}
      {sizedFor?.length ? (
        <span className="grid">
          <span className="col-start-1 row-start-1">{children}</span>
          {sizedFor.map((label) => <span key={label} aria-hidden className="invisible col-start-1 row-start-1">{label}</span>)}
        </span>
      ) : children}
    </button>
  );
}

/** Goes somewhere, so it's a link, styled like a button: opens in a new tab, reads as a link. */
export function ButtonLink({ variant = "secondary", className = "", ...props }: ComponentProps<typeof NextLink> & { variant?: keyof typeof VARIANTS }) {
  return <NextLink className={`focus-ring press inline-flex h-control shrink-0 items-center justify-center gap-2 rounded-md px-3 text-md font-medium ${VARIANTS[variant]} ${className}`} {...props} />;
}
