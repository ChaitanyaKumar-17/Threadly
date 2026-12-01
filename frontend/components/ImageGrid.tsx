"use client";

import { useState } from "react";
import { ChevronLeft, ChevronRight, GripVertical, Trash2 } from "lucide-react";

import { imagesApi } from "@/lib/api";
import type { ImageItem } from "@/lib/types";
import { cn } from "@/lib/utils";

interface ImageGridProps {
  images: ImageItem[];
  disabled?: boolean;
  onReorder: (imageIds: number[]) => Promise<void>;
  onUpdateAltText: (imageId: number, altText: string) => Promise<void>;
  onDelete: (imageId: number) => Promise<void>;
}

export function ImageGrid({
  images,
  disabled = false,
  onReorder,
  onUpdateAltText,
  onDelete,
}: ImageGridProps) {
  const [dragId, setDragId] = useState<number | null>(null);
  const [altDrafts, setAltDrafts] = useState<Record<number, string>>({});

  if (images.length === 0) return null;

  const moveIndex = async (fromIdx: number, toIdx: number) => {
    if (toIdx < 0 || toIdx >= images.length || fromIdx === toIdx) return;
    const copy = [...images];
    const [moved] = copy.splice(fromIdx, 1);
    copy.splice(toIdx, 0, moved);
    await onReorder(copy.map((i) => i.id));
  };

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {images.map((img, idx) => {
        const altValue = altDrafts[img.id] ?? img.alt_text ?? "";
        return (
          <div
            key={img.id}
            draggable={!disabled}
            onDragStart={() => setDragId(img.id)}
            onDragOver={(e) => e.preventDefault()}
            onDrop={() => {
              if (dragId === null || dragId === img.id) return;
              const fromIdx = images.findIndex((i) => i.id === dragId);
              setDragId(null);
              if (fromIdx !== -1) void moveIndex(fromIdx, idx);
            }}
            className={cn(
              "space-y-2 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2.5",
              dragId === img.id && "border-[var(--gold)] opacity-60"
            )}
          >
            <div className="relative overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)]">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={imagesApi.fileUrl(img.id)}
                alt={img.alt_text || img.filename}
                className="h-36 w-full object-cover"
              />
              <div className="absolute left-1.5 top-1.5 flex items-center gap-1 rounded-md bg-black/70 px-1.5 py-0.5 text-[10px] font-medium text-white">
                <GripVertical className="h-3 w-3" />#{idx + 1}
              </div>
              <div className="absolute right-1.5 top-1.5 flex items-center gap-1">
                <button
                  type="button"
                  disabled={disabled || idx === 0}
                  onClick={() => void moveIndex(idx, idx - 1)}
                  aria-label="Move image earlier"
                  className="rounded-md bg-black/70 p-1 text-white hover:bg-black disabled:opacity-30"
                >
                  <ChevronLeft className="h-3 w-3" />
                </button>
                <button
                  type="button"
                  disabled={disabled || idx === images.length - 1}
                  onClick={() => void moveIndex(idx, idx + 1)}
                  aria-label="Move image later"
                  className="rounded-md bg-black/70 p-1 text-white hover:bg-black disabled:opacity-30"
                >
                  <ChevronRight className="h-3 w-3" />
                </button>
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => void onDelete(img.id)}
                  aria-label="Remove image"
                  className="rounded-md bg-red-600/90 p-1 text-white hover:bg-red-600 disabled:opacity-40"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            </div>

            <input
              type="text"
              disabled={disabled}
              value={altValue}
              onChange={(e) =>
                setAltDrafts((prev) => ({ ...prev, [img.id]: e.target.value }))
              }
              onBlur={() => {
                if ((img.alt_text ?? "") !== altValue) {
                  void onUpdateAltText(img.id, altValue);
                }
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  void onUpdateAltText(img.id, altValue);
                }
              }}
              placeholder="Add alt text (accessibility)..."
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-[11px] outline-none focus:border-[var(--accent)]"
            />
          </div>
        );
      })}
    </div>
  );
}
