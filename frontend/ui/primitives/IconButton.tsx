import type { ButtonHTMLAttributes, Ref } from "react";
import { Icon, type IconName } from "@/ui/icons";
import { Tooltip } from "./Tooltip";

export interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  icon: IconName;
  label: string;
  /** Off for close buttons: a tooltip inside an overlay takes the first Escape press. */
  tooltip?: boolean;
  /** control: a square of the theme's control height; inline: small, inside a chip or a line. */
  size?: "control" | "inline";
  /** Drawn solid: what it turns on is on, such as a star. */
  filled?: boolean;
  ref?: Ref<HTMLButtonElement>;
}

export function IconButton({ icon, label, tooltip = true, size = "control", filled = false, className = "", ...props }: IconButtonProps) {
  const button = (
    <button
      type="button"
      aria-label={label}
      className={`focus-ring press inline-flex items-center justify-center rounded-md ${size === "control" ? "size-control shrink-0" : "p-px"} text-ink-secondary hover:bg-hover hover:text-ink-primary disabled:cursor-not-allowed disabled:opacity-60 ${className}`}
      {...props}
    >
      <Icon name={icon} filled={filled} />
    </button>
  );
  return tooltip ? <Tooltip content={label}>{button}</Tooltip> : button;
}
