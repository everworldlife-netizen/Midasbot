import React, { useState } from 'react';
import { MessageSquare, Settings, Activity } from 'lucide-react';

interface NavItem {
  id: string;
  label: string;
  icon: React.ReactNode;
}

export default function Sidebar() {
  const [activeNav, setActiveNav] = useState<string>('chat');

  const navItems: NavItem[] = [
    {
      id: 'chat',
      label: 'Chat',
      icon: <MessageSquare size={18} />,
    },
    {
      id: 'settings',
      label: 'Settings',
      icon: <Settings size={18} />,
    },
    {
      id: 'resources',
      label: 'Resources',
      icon: <Activity size={18} />,
    },
  ];

  return (
    <div className="w-64 bg-white/[0.02] backdrop-blur-[2px] border-r border-white/5 p-6 flex flex-col">
      {/* Logo/Header */}
      <div className="mb-8">
        <h1 className="text-white font-bold text-xl tracking-tight">
          PicoClaw
        </h1>
        <p className="text-white/50 text-xs mt-1">Monitoring Dashboard</p>
      </div>

      {/* Navigation Items */}
      <nav className="space-y-2">
        {navItems.map((item) => (
          <div
            key={item.id}
            onClick={() => setActiveNav(item.id)}
            className={`
              flex items-center gap-3 p-3 rounded-xl cursor-pointer transition-all
              ${
                activeNav === item.id
                  ? 'bg-[#22c55e] text-white shadow-lg shadow-[#22c55e]/20'
                  : 'text-white/70 hover:bg-white/5 hover:text-white'
              }
            `}
          >
            {item.icon}
            <span className="font-medium text-sm">{item.label}</span>
          </div>
        ))}
      </nav>

      {/* Spacer */}
      <div className="flex-1" />

      {/* Footer Info */}
      <div className="mt-auto pt-6 border-t border-white/5">
        <div className="text-xs text-white/50">
          <div className="flex items-center gap-2 mb-2">
            <div className="w-2 h-2 bg-[#22c55e] rounded-full animate-pulse" />
            <span>System Online</span>
          </div>
          <div className="text-white/30">v1.0.0</div>
        </div>
      </div>
    </div>
  );
}
