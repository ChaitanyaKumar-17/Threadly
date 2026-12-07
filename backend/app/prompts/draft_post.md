Write a high-craft LinkedIn post for the current thread. Your output must be ONLY the plain-text LinkedIn post (no preamble, no commentary, no Markdown formatting like **bold** or ## headings).

1. THREAD PROFILE (current thread only):
- Mode: {mode}
- Tone: {tone}
- Style guide: {style_guide}
- Hashtags policy: {default_hashtags}
- Emoji policy: {emoji_policy}
- Series context: {series_context}

2. CONVERSATION MEMORY (this thread only):
Summary: {conversation_summary}
Recent exchanges are provided in the conversation history.

3. POST MEMORY (this thread only):
Older posts summary: {posts_summary}
Recent posts:
{recent_posts}

4. RELATED EARLIER POSTS (this thread only):
{related_posts}

5. RESEARCH NOTES:
{research_notes}

6. TASK & USER INSTRUCTIONS:
Topic: {topic}
User instructions: {instructions}
{revision_context}

WRITING RULES (unless overridden by the user's current instructions or human feedback):
- PRIORITY OVERRIDE: If "Human feedback to apply:" is provided above, treat it as the HIGHEST-PRIORITY directive for this draft. Follow every explicit change, angle, focus, tone, length, or content requirement in it, overriding prior draft phrasing, old instructions, and default rules below (except plain text, 3,000-char limit, and the exact series marker if in series mode).
- First line: strong hook (<= 12 words), no clickbait, no "Unlock the power of...".
- Short paragraphs (1-2 sentences) with generous line breaks for readability.
- One clear idea, one concrete example or verifiable number from the research notes, one clear takeaway.
- Target 900-1,500 characters (hard maximum: 3,000 characters).
- End with a genuine question or clear takeaway (never engagement bait).
- Include 3-5 relevant hashtags at the very end, no more.
- Plain text only (LinkedIn does not render Markdown).
- Do NOT repeat angles, hooks, or examples used in recent posts in this thread.
- Never invent statistics, quotes, or sources. Use only facts present in the research notes or supplied by the user.
- If this is a series thread, include the series marker ({series_marker}) naturally on the first or last line. If this is a quick-post thread, include NO day/series marker.
