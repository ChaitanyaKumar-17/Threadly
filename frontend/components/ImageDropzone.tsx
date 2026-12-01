"use client";

import { useRef, useState } from "react";
import { ImagePlus, Loader2 } from "lucide-react";

import { cn } from "@/lib/utils";

interface ImageDropzoneProps {
  currentCount: number;
  maxImages?: number;
  isUploading: boolean;
  onFilesSelected: (files: File[]) => Promise<void>;
}

export function ImageDropzone({
  currentCount,
  maxImages = 9,
  isUploading,
  onFilesSelected,
}: ImageDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const remaining = Math.max(0, maxImages - currentCount);

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0 || remaining === 0) return;
    const files = Array.from(fileList).slice(0, remaining);
    await onFilesSelected(files);
  };

  return (
    <div className="space-y-2">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (remaining > 0) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          void handleFiles(e.dataTransfer.files);
        }}
        onClick={() => {
          if (remaining > 0 && !isUploading) inputRef.current?.click();
        }}
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed p-5 text-center transition",
          dragging
            ? "border-[var(--gold)] bg-[var(--gold-soft)]"
            : "border-[var(--border)] bg-[var(--bg)] hover:border-[var(--gold-border)]",
          (remaining === 0 || isUploading) && "cursor-not-allowed opacity-60"
        )}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept="image/jpeg,image/png,image/gif"
          className="hidden"
          onChange={(e) => {
            void handleFiles(e.target.files);
            e.target.value = "";
          }}
        />
        {isUploading ? (
          <Loader2 className="mb-2 h-5 w-5 animate-spin text-[var(--gold)]" />
        ) : (
          <ImagePlus className="mb-2 h-5 w-5 text-[var(--gold)]" />
        )}
        <p className="text-xs font-medium text-[var(--text)]">
          {remaining === 0
            ? "Maximum of 9 images reached"
            : "Drag & drop images here, or click to upload"}
        </p>
        <p className="mt-1 text-[11px] text-[var(--text-muted)]">
          JPEG, PNG, GIF · {currentCount}/{maxImages} attached · 1 image = single image post, 2+ =
          multi-image post.
        </p>
      </div>
    </div>
  );
}
