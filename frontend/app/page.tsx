import ChatWindow from "./components/chatwindow";

export default function Home() {
  return (
    <main className="min-h-screen bg-gradient-to-br from-[#1a1210] via-[#2a1a16] to-[#1a1210] p-6 md:p-12">
      <div className="max-w-4xl mx-auto">
        <h1 className="text-3xl font-bold text-[#FFD4B8] mb-2 text-center">
          Med Research
        </h1>
        <p className="text-[#E8A87C]/60 text-center mb-8">
          Evidence-grounded health & science assistant
        </p>
        <ChatWindow />
      </div>
    </main>
  );
}