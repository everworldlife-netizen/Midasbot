import React, { useState, useEffect, useRef } from 'react';
import { Activity } from 'lucide-react';

interface StatsData {
  ram_usage: number;
  uptime: string;
}

export default function StatsGraph() {
  const [stats, setStats] = useState<StatsData>({ ram_usage: 0, uptime: '0s' });
  const [ramHistory, setRamHistory] = useState<number[]>(new Array(30).fill(0));
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    // Fetch stats from API
    const fetchStats = async () => {
      try {
        const response = await fetch('/api/stats');
        const data = await response.json();
        setStats(data);

        // Update RAM history for graph
        setRamHistory((prev) => {
          const newHistory = [...prev.slice(1), data.ram_usage || 0];
          return newHistory;
        });
      } catch (error) {
        // Fallback to mock data if API is not available
        const mockRamUsage = 45 + Math.random() * 10;
        setStats({
          ram_usage: mockRamUsage,
          uptime: '2h 34m',
        });
        setRamHistory((prev) => [...prev.slice(1), mockRamUsage]);
      }
    };

    // Initial fetch
    fetchStats();

    // Poll every 2 seconds
    const interval = setInterval(fetchStats, 2000);

    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    // Draw the graph on canvas
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Set canvas size
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    ctx.scale(dpr, dpr);

    // Clear canvas
    ctx.clearRect(0, 0, rect.width, rect.height);

    // Draw grid lines
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.05)';
    ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const y = (rect.height / 4) * i;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(rect.width, y);
      ctx.stroke();
    }

    // Draw the graph line
    ctx.strokeStyle = '#22c55e';
    ctx.lineWidth = 2;
    ctx.beginPath();

    const stepX = rect.width / (ramHistory.length - 1);
    const maxValue = 100;

    ramHistory.forEach((value, index) => {
      const x = index * stepX;
      const y = rect.height - (value / maxValue) * rect.height;

      if (index === 0) {
        ctx.moveTo(x, y);
      } else {
        ctx.lineTo(x, y);
      }
    });

    ctx.stroke();

    // Draw fill gradient
    ctx.lineTo(rect.width, rect.height);
    ctx.lineTo(0, rect.height);
    ctx.closePath();

    const gradient = ctx.createLinearGradient(0, 0, 0, rect.height);
    gradient.addColorStop(0, 'rgba(34, 197, 94, 0.2)');
    gradient.addColorStop(1, 'rgba(34, 197, 94, 0)');
    ctx.fillStyle = gradient;
    ctx.fill();

    // Draw current value indicator
    const lastValue = ramHistory[ramHistory.length - 1];
    const lastX = rect.width;
    const lastY = rect.height - (lastValue / maxValue) * rect.height;

    ctx.fillStyle = '#22c55e';
    ctx.beginPath();
    ctx.arc(lastX, lastY, 4, 0, Math.PI * 2);
    ctx.fill();

    // Add glow effect
    ctx.shadowBlur = 10;
    ctx.shadowColor = '#22c55e';
    ctx.beginPath();
    ctx.arc(lastX, lastY, 4, 0, Math.PI * 2);
    ctx.fill();
  }, [ramHistory]);

  return (
    <div className="bg-white/[0.02] border border-white/5 rounded-2xl p-5 backdrop-blur-sm">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-white font-bold flex items-center gap-2">
          <Activity size={16} className="text-[#22c55e]" />
          System Stats
        </h3>
        <div className="text-xs text-white/50">{stats.uptime}</div>
      </div>

      {/* RAM Usage Display */}
      <div className="mb-4">
        <div className="flex justify-between items-baseline mb-2">
          <span className="text-xs text-white/70">RAM Usage</span>
          <span className="text-2xl font-bold text-[#22c55e]">
            {stats.ram_usage.toFixed(1)}%
          </span>
        </div>
        <div className="w-full bg-white/5 rounded-full h-2 overflow-hidden">
          <div
            className="bg-[#22c55e] h-full rounded-full transition-all duration-500"
            style={{ width: `${stats.ram_usage}%` }}
          />
        </div>
      </div>

      {/* Graph Canvas */}
      <div className="relative h-32 bg-black/20 rounded-xl overflow-hidden border border-white/5">
        <canvas
          ref={canvasRef}
          className="w-full h-full"
          style={{ width: '100%', height: '100%' }}
        />

        {/* Y-axis labels */}
        <div className="absolute left-2 top-0 h-full flex flex-col justify-between py-2 text-[10px] text-white/30 pointer-events-none">
          <span>100%</span>
          <span>75%</span>
          <span>50%</span>
          <span>25%</span>
          <span>0%</span>
        </div>
      </div>

      {/* Additional Stats */}
      <div className="mt-4 grid grid-cols-2 gap-3">
        <div className="bg-black/20 rounded-lg p-3 border border-white/5">
          <div className="text-[10px] text-white/50 mb-1">CPU Cores</div>
          <div className="text-sm font-semibold text-white">4</div>
        </div>
        <div className="bg-black/20 rounded-lg p-3 border border-white/5">
          <div className="text-[10px] text-white/50 mb-1">Total RAM</div>
          <div className="text-sm font-semibold text-white">8 GB</div>
        </div>
      </div>
    </div>
  );
}
