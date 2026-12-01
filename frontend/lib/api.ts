import type {
  AppSettings,
  AppSettingsUpdate,
  ChatMessage,
  ConvertToSeriesInput,
  DraftItem,
  OutlineItem,
  PostItem,
  ResumeDecisionInput,
  Thread,
  ThreadCreateInput,
  ThreadStateResponse,
  ThreadUpdateInput,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000/api";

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
};

