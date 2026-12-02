import type {
  AppSettings,
  AppSettingsUpdate,
  ChatMessage,
  ConvertToSeriesInput,
  DraftItem,
  ImageItem,
  LinkedInStatus,
  OutlineItem,
  PostItem,
  ResumeDecisionInput,
  SearchResult,
  Thread,
  ThreadCreateInput,
  ThreadStateResponse,
  ThreadUpdateInput,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000/api";
const API_ORIGIN = API_BASE.replace(/\/api$/, "");

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = (await res.json()) as { detail?: string };
      if (data.detail) detail = data.detail;
    } catch {
      // ignore non-JSON error responses
    }
    throw new Error(detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const threadsApi = {
  list(params?: { archived?: boolean; q?: string }): Promise<Thread[]> {
    const sp = new URLSearchParams();
    if (params?.archived !== undefined) sp.set("archived", String(params.archived));
    if (params?.q?.trim()) sp.set("q", params.q.trim());
    const qs = sp.toString();
    return apiFetch<Thread[]>(`/threads${qs ? `?${qs}` : ""}`);
  },

  create(payload: ThreadCreateInput): Promise<Thread> {
    return apiFetch<Thread>("/threads", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  get(id: number): Promise<Thread> {
    return apiFetch<Thread>(`/threads/${id}`);
  },

  update(id: number, payload: ThreadUpdateInput): Promise<Thread> {
    return apiFetch<Thread>(`/threads/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  fork(id: number): Promise<Thread> {
    return apiFetch<Thread>(`/threads/${id}/fork`, {
      method: "POST",
    });
  },

  updateOutline(id: number, items: OutlineItem[]): Promise<Thread> {
    return apiFetch<Thread>(`/threads/${id}/outline`, {
      method: "PUT",
      body: JSON.stringify({ items }),
    });
  },

  convertToSeries(id: number, payload: ConvertToSeriesInput): Promise<Thread> {
    return apiFetch<Thread>(`/threads/${id}/convert-to-series`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  remove(id: number): Promise<void> {
    return apiFetch<void>(`/threads/${id}`, {
      method: "DELETE",
    });
  },
};

export const settingsApi = {
  get(): Promise<AppSettings> {
    return apiFetch<AppSettings>("/settings");
  },

  update(payload: AppSettingsUpdate): Promise<AppSettings> {
    return apiFetch<AppSettings>("/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },
};

export interface StreamCallbacks {
  onEvent: (eventName: string, data: Record<string, unknown>) => void;
}

async function consumeSseResponse(
  response: Response,
  callbacks: StreamCallbacks
): Promise<void> {
  if (!response.ok || !response.body) {
    let detail = `Stream failed (${response.status})`;
    try {
      const json = (await response.json()) as { detail?: string };
      if (json.detail) detail = json.detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sepIndex = buffer.indexOf("\n\n");
    while (sepIndex !== -1) {
      const rawFrame = buffer.slice(0, sepIndex);
      buffer = buffer.slice(sepIndex + 2);

      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of rawFrame.split(/\r?\n/)) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }

      if (dataLines.length > 0) {
        try {
          const parsed = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
          callbacks.onEvent(eventName, parsed);
        } catch {
          // ignore malformed frame
        }
      }
      sepIndex = buffer.indexOf("\n\n");
    }
  }
}

export const messagesApi = {
  list(threadId: number): Promise<ChatMessage[]> {
    return apiFetch<ChatMessage[]>(`/threads/${threadId}/messages`);
  },

  getState(threadId: number): Promise<ThreadStateResponse> {
    return apiFetch<ThreadStateResponse>(`/threads/${threadId}/state`);
  },

  async streamMessage(
    threadId: number,
    content: string,
    callbacks: StreamCallbacks
  ): Promise<void> {
    const res = await fetch(`${API_BASE}/threads/${threadId}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content }),
    });
    await consumeSseResponse(res, callbacks);
  },

  async streamResume(
    threadId: number,
    decision: ResumeDecisionInput,
    callbacks: StreamCallbacks
  ): Promise<void> {
    const res = await fetch(`${API_BASE}/threads/${threadId}/resume`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(decision),
    });
    await consumeSseResponse(res, callbacks);
  },
};

export const postsApi = {
  listForThread(threadId: number): Promise<PostItem[]> {
    return apiFetch<PostItem[]>(`/threads/${threadId}/posts`);
  },

  get(postId: number): Promise<PostItem> {
    return apiFetch<PostItem>(`/posts/${postId}`);
  },

  update(
    postId: number,
    payload: { topic?: string; final_text?: string }
  ): Promise<PostItem> {
    return apiFetch<PostItem>(`/posts/${postId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  listDrafts(postId: number): Promise<DraftItem[]> {
    return apiFetch<DraftItem[]>(`/posts/${postId}/drafts`);
  },

  publish(
    postId: number,
    confirmPublish = true
  ): Promise<{ post: PostItem; dry_run: boolean; message: string }> {
    return apiFetch<{ post: PostItem; dry_run: boolean; message: string }>(
      `/posts/${postId}/publish`,
      {
        method: "POST",
        body: JSON.stringify({ confirm_publish: confirmPublish }),
      }
    );
  },
};

async function uploadFormData<T>(path: string, formData: FormData): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    let detail = `Upload failed (${res.status})`;
    try {
      const data = (await res.json()) as { detail?: string };
      if (data.detail) detail = data.detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const imagesApi = {
  fileUrl(imageId: number): string {
    return `${API_ORIGIN}/api/images/${imageId}/file`;
  },

  listForThread(threadId: number, unattachedOnly = false): Promise<ImageItem[]> {
    const qs = unattachedOnly ? "?unattached_only=true" : "";
    return apiFetch<ImageItem[]>(`/threads/${threadId}/images${qs}`);
  },

  uploadToThread(threadId: number, file: File, altText?: string): Promise<ImageItem> {
    const fd = new FormData();
    fd.append("file", file);
    if (altText?.trim()) fd.append("alt_text", altText.trim());
    return uploadFormData<ImageItem>(`/threads/${threadId}/images`, fd);
  },

  uploadToPost(postId: number, file: File, altText?: string): Promise<ImageItem> {
    const fd = new FormData();
    fd.append("file", file);
    if (altText?.trim()) fd.append("alt_text", altText.trim());
    return uploadFormData<ImageItem>(`/posts/${postId}/images`, fd);
  },

  update(
    imageId: number,
    payload: { alt_text?: string | null; position?: number }
  ): Promise<ImageItem> {
    return apiFetch<ImageItem>(`/images/${imageId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  reorderForPost(postId: number, imageIds: number[]): Promise<ImageItem[]> {
    return apiFetch<ImageItem[]>(`/posts/${postId}/images/reorder`, {
      method: "PUT",
      body: JSON.stringify({ image_ids: imageIds }),
    });
  },

  remove(imageId: number): Promise<void> {
    return apiFetch<void>(`/images/${imageId}`, {
      method: "DELETE",
    });
  },
};

export const linkedinApi = {
  status(): Promise<LinkedInStatus> {
    return apiFetch<LinkedInStatus>("/linkedin/status");
  },

  loginUrl(): string {
    return `${API_BASE}/linkedin/login`;
  },

  disconnect(): Promise<LinkedInStatus> {
    return apiFetch<LinkedInStatus>("/linkedin/disconnect", {
      method: "POST",
    });
  },
};

export const searchApi = {
  query(q: string, threadId?: number): Promise<SearchResult[]> {
    const sp = new URLSearchParams({ q });
    if (threadId !== undefined) sp.set("thread_id", String(threadId));
    return apiFetch<SearchResult[]>(`/search?${sp.toString()}`);
  },
};

export const exportApi = {
  threadUrl(threadId: number, format: "md" | "json"): string {
    return `${API_BASE}/threads/${threadId}/export?format=${format}`;
  },

  allUrl(format: "md" | "json"): string {
    return `${API_BASE}/export?format=${format}`;
  },
};

