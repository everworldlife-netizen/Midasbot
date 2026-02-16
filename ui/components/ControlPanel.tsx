import React, { useState } from 'react';
import { Check, X, Key, Zap } from 'lucide-react';
import StatsGraph from './StatsGraph';

interface Tool {
  id: string;
  name: string;
  enabled: boolean;
}

interface ApiKey {
  name: string;
  value: string;
  masked: boolean;
}

export default function ControlPanel() {
  const [tools, setTools] = useState<Tool[]>([
    { id: 'brave', name: 'Brave Search', enabled: true },
    { id: 'planning', name: 'Planning Module', enabled: true },
    { id: 'voice', name: 'Voice Transcription', enabled: false },
  ]);

  const [apiKeys] = useState<ApiKey[]>([
    { name: 'OpenAI', value: 'sk-...xyz123', masked: true },
    { name: 'Anthropic', value: 'sk-...abc789', masked: true },
  ]);

  const toggleTool = (id: string) => {
    setTools((prev) =>
      prev.map((tool) =>
        tool.id === id ? { ...tool, enabled: !tool.enabled } : tool
      )
    );
  };

  return (
    <div className="w-80 p-4 space-y-4 overflow-y-auto">
      {/* Tools Toggle Panel */}
      <div className="bg-white/[0.02] border border-white/5 rounded-2xl p-5 backdrop-blur-sm">
        <div className="flex items-center gap-2 mb-4">
          <Zap size={16} className="text-[#22c55e]" />
          <h3 className="text-white font-bold">Tools</h3>
        </div>

        <div className="space-y-3">
          {tools.map((tool) => (
            <div
              key={tool.id}
              onClick={() => toggleTool(tool.id)}
              className="flex justify-between items-center cursor-pointer group"
            >
              <span
                className={`text-xs transition-colors ${
                  tool.enabled ? 'text-[#22c55e]' : 'text-white/70'
                }`}
              >
                {tool.name}
              </span>
              <div
                className={`
                  relative w-10 h-5 rounded-full transition-all
                  ${tool.enabled ? 'bg-[#22c55e]' : 'bg-white/10'}
                `}
              >
                <div
                  className={`
                    absolute top-0.5 w-4 h-4 bg-white rounded-full transition-all shadow-lg
                    ${tool.enabled ? 'left-5' : 'left-0.5'}
                  `}
                />
              </div>
            </div>
          ))}
        </div>

        {/* Active Tools Count */}
        <div className="mt-4 pt-4 border-t border-white/5">
          <div className="text-xs text-white/50">
            <span className="text-[#22c55e] font-semibold">
              {tools.filter((t) => t.enabled).length}
            </span>{' '}
            / {tools.length} tools active
          </div>
        </div>
      </div>

      {/* API Keys Panel */}
      <div className="bg-white/[0.02] border border-white/5 rounded-2xl p-5 backdrop-blur-sm opacity-70">
        <div className="flex items-center gap-2 mb-4">
          <Key size={16} className="text-[#22c55e]" />
          <h3 className="text-white font-bold">API Keys</h3>
        </div>

        <div className="space-y-3">
          {apiKeys.map((key, index) => (
            <div key={index} className="space-y-2">
              <div className="flex justify-between items-center">
                <span className="text-xs text-white/70">{key.name}</span>
                <div className="flex items-center gap-2">
                  <div className="w-2 h-2 bg-[#22c55e] rounded-full" />
                  <span className="text-[10px] text-[#22c55e]">Active</span>
                </div>
              </div>
              <div className="bg-[#22c55e]/10 border border-[#22c55e]/20 text-[#22c55e] px-3 py-1 rounded text-xs font-mono">
                {key.value}
              </div>
            </div>
          ))}
        </div>

        {/* Add Key Button */}
        <button className="w-full mt-4 bg-white/5 hover:bg-white/10 border border-white/10 rounded-lg py-2 text-xs text-white/70 hover:text-white transition-all">
          + Add API Key
        </button>
      </div>

      {/* Stats Graph */}
      <StatsGraph />

      {/* System Status Panel */}
      <div className="bg-white/[0.02] border border-white/5 rounded-2xl p-5 backdrop-blur-sm">
        <h3 className="text-white font-bold mb-4">System Status</h3>

        <div className="space-y-3">
          <div className="flex justify-between items-center text-xs">
            <span className="text-white/70">Database</span>
            <span className="flex items-center gap-2 text-[#22c55e]">
              <Check size={12} /> Connected
            </span>
          </div>
          <div className="flex justify-between items-center text-xs">
            <span className="text-white/70">API Server</span>
            <span className="flex items-center gap-2 text-[#22c55e]">
              <Check size={12} /> Running
            </span>
          </div>
          <div className="flex justify-between items-center text-xs">
            <span className="text-white/70">WebSocket</span>
            <span className="flex items-center gap-2 text-[#22c55e]">
              <Check size={12} /> Active
            </span>
          </div>
        </div>

        {/* Response Time */}
        <div className="mt-4 pt-4 border-t border-white/5">
          <div className="flex justify-between items-baseline">
            <span className="text-xs text-white/50">Avg Response Time</span>
            <span className="text-lg font-bold text-[#22c55e]">127ms</span>
          </div>
          <div className="w-full bg-white/5 rounded-full h-1 mt-2">
            <div className="bg-[#22c55e] h-full rounded-full w-[30%]" />
          </div>
        </div>
      </div>
    </div>
  );
}
