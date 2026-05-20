import { Routes, Route, Navigate } from 'react-router-dom';
import { ChatProvider } from './contexts/ChatContext';
import Navbar from './components/Navbar';
import FileManager from './pages/FileManager';
import Chat from './pages/Chat';

function App() {
  return (
    <ChatProvider>
      <div className="min-h-screen bg-cream-canvas">
        <Navbar />
        <main className="pt-16">
          <Routes>
            <Route path="/files" element={<FileManager />} />
            <Route path="/chat" element={<Chat />} />
            <Route path="/" element={<Navigate to="/files" replace />} />
          </Routes>
        </main>
      </div>
    </ChatProvider>
  );
}

export default App;
