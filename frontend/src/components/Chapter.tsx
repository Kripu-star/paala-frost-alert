import type { ReactNode } from "react";

interface Props {
  number: string;
  title: string;
  children: ReactNode;
}

export function Chapter({ number, title, children }: Props) {
  return (
    <section className="chapter">
      <h2 className="chapter-title">
        <span className="chapter-number">{number}</span>
        {title}
      </h2>
      {children}
    </section>
  );
}
