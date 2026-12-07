Generate 2 to 4 distinct, specific web search queries to research the LinkedIn post topic below.

Topic: {topic}
User instructions: {instructions}

Rules:
- If User instructions specify a research focus, angle, technology, comparison, timeframe, or question (not "None"), ALL queries MUST directly target what the user asked for rather than falling back to generic topic queries.
- Otherwise, cover:
  1. Core concept / official documentation or primary source
  2. A recent development, benchmark, or verifiable statistic
  3. A practical real-world example or engineering pattern
  4. A common misconception or pitfall

Prefer queries that surface primary sources (official docs, engineering blogs, research papers).
Return ONLY a JSON array of 2 to 4 query strings, with no markdown fences or extra text.
