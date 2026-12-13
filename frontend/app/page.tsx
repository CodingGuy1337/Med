import ChatWindow from "./components/chatwindow";

export default function Home() {
  return (
    <main className="p-8">
      <h1 className="text-2xl font-bold mb-6">Research Assistant</h1>
      <ChatWindow />
    </main>
  );
}