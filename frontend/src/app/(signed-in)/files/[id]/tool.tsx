import type { ComponentProps } from "react";

import { Icon } from "./line-icon";

type ToolProps = Omit<ComponentProps<"button">, "name"> & {
  name: string;
  keys?: string;
  shape: ComponentProps<typeof Icon>["shape"];
  /** Shown beside the icon if that alone would not be clear. */
  text?: string;
};

export function Tool({ name, keys, shape, text, ...rest }: ToolProps) {
  return (
    <button
      type="button"
      className="tool"
      aria-label={name}
      title={keys ? `${name} (${keys})` : name}
      {...rest}
    >
      <Icon shape={shape} />
      {text}
    </button>
  );
}
