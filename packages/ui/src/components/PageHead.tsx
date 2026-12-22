import type { ReactNode } from "react";

/** 3.0.0: the head of every page on its sheet. The name large, one line below it, buttons on the right. */
export function PageHead({ title, sub, children }: { title: string; sub?: ReactNode; children?: ReactNode }) {
  return (
    <header className="osone-page-head">
      <div>
        <h2>{title}</h2>
        {sub && <p>{sub}</p>}
      </div>
      {children && <div className="osone-page-tools">{children}</div>}
    </header>
  );
}
