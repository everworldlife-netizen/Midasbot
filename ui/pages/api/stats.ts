import type { NextApiRequest, NextApiResponse } from 'next';

interface StatsResponse {
  ram_usage: number;
  uptime: string;
}

export default function handler(
  req: NextApiRequest,
  res: NextApiResponse<StatsResponse>
) {
  // Mock data - replace with actual system stats
  const ramUsage = 45 + Math.random() * 15; // Random between 45-60%

  // Calculate uptime (mock)
  const uptimeSeconds = Math.floor(Date.now() / 1000) % 86400;
  const hours = Math.floor(uptimeSeconds / 3600);
  const minutes = Math.floor((uptimeSeconds % 3600) / 60);
  const uptime = `${hours}h ${minutes}m`;

  res.status(200).json({
    ram_usage: parseFloat(ramUsage.toFixed(1)),
    uptime,
  });
}
