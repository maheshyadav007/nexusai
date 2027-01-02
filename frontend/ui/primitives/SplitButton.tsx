"use client";

import { useState } from "react";
import { Icon } from "@/ui/icons";
import { Button } from "./Button";
import { Menu } from "./Menu";

/** One button with two ways to press it: the one shown, and an arrow offering only the other.
 *  Picking it there changes the button's words; nothing happens until the button is pressed. */
export function SplitButton({ choices, more, onPress, loading, disabled }: { choices: readonly [string, string]; more: string; onPress: (second: boolean) => void; loading?: boolean; disabled?: boolean }) {
  const [second, setSecond] = useState(false);
  const other = choices[second ? 0 : 1];
  return (
    <span className="inline-flex gap-px">
      <Button variant="primary" className="rounded-r-none" {...(loading === undefined ? {} : { loading })} disabled={!!disabled} sizedFor={choices} onClick={() => onPress(second)}>
        {choices[second ? 1 : 0]}
      </Button>
      <Menu
        items={[{ id: "other", label: other, onSelect: () => setSecond(!second) }]}
        trigger={
          <Button variant="primary" className="rounded-l-none" aria-label={more} disabled={!!disabled || !!loading}>
            <Icon name="chevronDown" className="h-3 w-3" />
          </Button>
        }
      />
    </span>
  );
}
