import type { Metadata, Viewport } from "next";
import "../globals.css";
import "@/components/workspace/workspace.css";
import "@/components/workspace/craft.css";
import "@/components/workspace/deck.css";
import "@/components/workspace/desktop.css";
import "@/components/workspace/diagram.css";
import "@/components/workspace/upgrade.css";
import "@/components/workspace/pastel-glass.css";
import "@/components/workspace/team.css";
import { TabletInstall } from "@/components/workspace/TabletInstall";

const base = process.env.NEXT_PUBLIC_PROJET_PLUS_BASE || "";

export const metadata: Metadata = {
  title: "Projet Plus — Gestion de projet",
  description:
    "Gérez vos tâches, plannings, documents et tableaux dans votre espace de travail local.",
  applicationName: "Projet Plus",
  icons: { icon: `${base}/icon-192.png`, apple: `${base}/icon-192.png` },
  manifest: base ? `${base}/manifest.webmanifest` : undefined,
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#14263d",
};

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr">
      <body><TabletInstall />{children}</body>
    </html>
  );
}
