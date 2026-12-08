"use client";

import Script from "next/script";
import { useRef } from "react";

declare global {
  interface Window {
    watchForAppUpdate?: (registration: ServiceWorkerRegistration, name: string) => void;
  }
}

export function TabletInstall() {
  const started = useRef(false);
  const base = process.env.NEXT_PUBLIC_PROJET_PLUS_BASE;
  if (!base) return null;
  return (
    <Script src={`${base}/pwa-updates.js`} onReady={() => {
      if (started.current || !("serviceWorker" in navigator)) return;
      started.current = true;
      void navigator.serviceWorker.register(`${base}/sw.js`)
        .then((registration) => window.watchForAppUpdate?.(registration, "Projet Plus"))
        .catch(() => undefined);
    }} />
  );
}
