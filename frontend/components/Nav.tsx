"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "指标对比" },
  { href: "/risk", label: "风险信号" },
  { href: "/chat", label: "财报问答" },
];

export default function Nav() {
  const pathname = usePathname();
  return (
    <header>
      <strong>Fin-Agent</strong>
      <nav>
        {LINKS.map(({ href, label }) => (
          <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}>
            {label}
          </Link>
        ))}
      </nav>
    </header>
  );
}
