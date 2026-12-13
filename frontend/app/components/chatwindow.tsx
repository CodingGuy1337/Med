"use client";

import { useState } from "react";

type Message = {
  role: "user" | "assistant";
  content: string;
};

export default function ChatWindow() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  async function sendMessage() {
    if (!input.trim() || loading) return;

    const userMessage: Message = { role: "user", content: input };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setLoading(true);

    try {
      const res = await fetch("http://localhost:8000/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: input }),
      });

      const data = await res.json();
      const assistantMessage: Message = {
        role: "assistant",
        content: data.answer || JSON.stringify(data, null, 2),
      };
      setMessages((prev) => [...prev, assistantMessage]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "Error talking to the backend." },
      ]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex flex-col h-[700px] max-w-3xl mx-auto rounded-2xl border border-[#E8A87C]/30 bg-[#1a1210]/80 backdrop-blur-md shadow-2xl shadow-[#E8A87C]/10 overflow-hidden">
      {/* Header */}
      <div className="px-6 py-4 border-b border-[#E8A87C]/20 bg-gradient-to-r from-[#2a1f1c] to-[#1a1210]">
        <h2 className="text-lg font-semibold text-[#FFD4B8]">Research Assistant</h2>
        <p className="text-sm text-[#E8A87C]/70">Grounded in PubMed evidence</p>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-6 space-y-4">
        {messages.length === 0 && (
          <div className="text-center text-[#E8A87C]/50 mt-20">
            Ask a health or science question to get started
          </div>
        )}
        {messages.map((msg, i) => (
          <div
            key={i}
            className={`flex ${
              msg.role === "user" ? "justify-end" : "justify-start"
            }`}
          >
            <div
              className={`max-w-[80%] px-4 py-3 rounded-2xl text-sm leading-relaxed ${
                msg.role === "user"
                  ? "bg-gradient-to-br from-[#E8A87C] to-[#D4956A] text-[#1a1210]"
                  : "bg-[#2a1f1c]/60 border border-[#E8A87C]/20 text-[#FFD4B8]"
              }`}
            >
              <pre className="whitespace-pre-wrap font-sans">{msg.content}</pre>
            </div>
          </div>
        ))}
        {loading && (
          <div className="flex justify-start">
            <div className="px-4 py-3 rounded-2xl bg-[#2a1f1c]/60 border border-[#E8A87C]/20 text-[#E8A87C]/70 text-sm">
              Searching literature...
            </div>
          </div>
        )}
      </div>

      {/* Input */}
      <div className="p-4 border-t border-[#E8A87C]/20 bg-[#1a1210]/50">
        <div className="flex gap-3">
          <input
            className="flex-1 bg-[#2a1f1c]/50 border border-[#E8A87C]/30 rounded-xl px-4 py-3 text-[#FFD4B8] placeholder-[#E8A87C]/40 focus:outline-none focus:border-[#E8A87C]/60 transition-colors"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && sendMessage()}
            placeholder="Ask about a health or science topic..."
          />
          <button
            onClick={sendMessage}
            disabled={loading}
            className="px-6 py-3 rounded-xl bg-gradient-to-r from-[#E8A87C] to-[#D4956A] text-[#1a1210] font-medium disabled:opacity-50 hover:opacity-90 transition-opacity"
          >
            Send
          </button>
        </div>
      </div>
    </div>
  );
}