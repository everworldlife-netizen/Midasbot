import React from 'react';
import Sidebar from './components/Sidebar';
import ChatArea from './components/ChatArea';
import ControlPanel from './components/ControlPanel';

export default function Dashboard() {
  return (
    <div className="h-screen w-screen bg-black flex overflow-hidden">
      {/* Left Sidebar Navigation */}
      <Sidebar />

      {/* Main Chat Area */}
      <ChatArea />

      {/* Right Control Panel */}
      <ControlPanel />
    </div>
  );
}
