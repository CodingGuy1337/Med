"use client";

import { useState } from "react";

type Suggestion = {
  type: "opposing" | "better_direction";
  suggestion: string;
  query: string;
};

type Result = {
  question: string;
  answer: string;
  papers_loaded: number;
  pmc_available: number;
  suggestion?: Suggestion;
} | null;

export default function ChatWindow() {
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<Result>(null);

  async function sendMessage(questionOverride?: string) {
    const question = questionOverride || input;
    if (!question.trim() || loading) return;

    setInput("");
    setLoading(true);
    setResult(null);

    try {
      const res = await fetch("http://localhost:8000/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });

      const data = await res.json();
      setResult({
        question,
        answer: data.answer || "No answer returned.",
        papers_loaded: data.papers_loaded || 0,
        pmc_available: data.pmc_available || 0,
        suggestion: data.suggestion,
      });
    } catch (err) {
      setResult({
        question,
        answer: "Error talking to the backend. Make sure it is running on port 8000.",
        papers_loaded: 0,
        pmc_available: 0,
      });
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col bg-gradient-to-br from-[#1a1210] via-[#2a1a16] to-[#1a1210]">
      <div className="flex-1 overflow-y-auto pb-32">
        <div className="max-w-3xl mx-auto px-6 py-12">
          {!result && !loading && (
            <div className="text-center mt-32">
              <h1 className="text-4xl font-bold text-[#FFD4B8] mb-3">Med Research</h1>
              <p className="text-[#E8A87C]/60 text-lg">
                Ask a health or science question grounded in PubMed
              </p>
            </div>
          )}

          {loading && (
            <div className="text-center mt-32 text-[#E8A87C]/70 text-lg">
              Searching the literature...
            </div>
          )}

          {result && (
            <article className="space-y-8">
              <header>
                <h1 className="text-3xl font-bold text-[#FFD4B8] leading-tight">
                  {result.question}
                </h1>
                <p className="mt-2 text-sm text-[#E8A87C]/50">
                  Based on {result.papers_loaded} paper{result.papers_loaded !== 1 ? "s" : ""}
                  {result.pmc_available > 0 && ` · ${result.pmc_available} with full text`}
                </p>
              </header>

              <div className="text-[#FFD4B8]/90 leading-relaxed whitespace-pre-wrap text-base">
                {result.answer}
              </div>

              {/* Opposing / better direction suggestion */}
              {result.suggestion && (
                <div className="border border-[#E8A87C]/30 rounded-xl p-5 bg-[#2a1f1c]/40">
                  <p className="text-xs uppercase tracking-wide text-[#E8A87C]/60 mb-1">
                    {result.suggestion.type === "opposing"
                      ? "Explore opposing evidence"
                      : "Better direction"}
                  </p>
                  <p className="text-[#FFD4B8]/80 text-sm mb-3">
                    {result.suggestion.suggestion}
                  </p>
                  <button
                    onClick={() => sendMessage(result.suggestion!.query)}
                    className="text-sm px-4 py-2 rounded-lg bg-[#E8A87C]/20 text-[#FFD4B8] hover:bg-[#E8A87C]/30 transition-colors"
                  >
                    Search: {result.suggestion.query}
                  </button>
                </div>
              )}

              <div className="border border-[#E8A87C]/20 rounded-xl p-6 bg-[#2a1f1c]/30">
                <p className="text-[#E8A87C]/40 text-sm text-center">
                  Charts will appear here when data is available
                </p>
              </div>
            </article>
          )}
        </div>
      </div>

      <div className="fixed bottom-0 left-0 right-0 p-4 bg-gradient-to-t from-[#1a1210] via-[#1a1210]/95 to-transparent">
        <div className="max-w-3xl mx-auto">
          <div className="flex gap-3 bg-[#2a1f1c]/80 backdrop-blur-md border border-[#E8A87C]/30 rounded-2xl p-2 shadow-lg shadow-[#E8A87C]/5">
            <input
              className="flex-1 bg-transparent px-4 py-3 text-[#FFD4B8] placeholder-[#E8A87C]/40 focus:outline-none"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && sendMessage()}
              placeholder="Ask a question..."
              disabled={loading}
            />
            <button
              onClick={() => sendMessage()}
              disabled={loading || !input.trim()}
              className="px-6 py-3 rounded-xl bg-gradient-to-r from-[#E8A87C] to-[#D4956A] text-[#1a1210] font-medium disabled:opacity-40 hover:opacity-90 transition-opacity"
            >
              {loading ? "..." : "Ask"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}