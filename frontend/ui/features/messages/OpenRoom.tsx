"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Skeleton } from "@/ui/primitives/Skeleton";

/** A link to a room (from a notification) opens it on the Messages page, beside the other rooms. */
export function OpenRoom({ id }: { id: number }) {
  const router = useRouter();
  useEffect(() => {
    router.replace(id > 0 ? `/messages?room=${id}` : "/messages");
  }, [id, router]);
  return <Skeleton className="h-6 w-full" />;
}
