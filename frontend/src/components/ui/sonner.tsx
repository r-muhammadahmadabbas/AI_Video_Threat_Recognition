"use client";

import { Toaster as Sonner } from "sonner";

export function Toaster() {
  return (
    <Sonner
      theme="dark"
      position="top-right"
      closeButton
      toastOptions={{
        classNames: {
          toast: "border-border-strong bg-surface-1 text-foreground shadow-lg shadow-black/30",
          description: "text-muted-foreground",
          actionButton: "bg-primary text-primary-foreground",
          cancelButton: "bg-surface-3 text-muted-foreground",
          closeButton: "bg-surface-3 border-border-strong",
        },
      }}
    />
  );
}
