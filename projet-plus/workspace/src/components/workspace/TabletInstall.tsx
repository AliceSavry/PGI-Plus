"use client";

import { useEffect } from "react";

export function TabletInstall() {
  useEffect(() => {
    const base = process.env.NEXT_PUBLIC_PROJET_PLUS_BASE;
    if (base && "serviceWorker" in navigator) {
      void navigator.serviceWorker.register(`${base}/sw.js`).catch(() => undefined);
    }
  }, []);
  return null;
}
