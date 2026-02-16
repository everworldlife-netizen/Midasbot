# PicoClaw Monitoring Dashboard

A modern, real-time monitoring dashboard for PicoClaw AI system built with Next.js, React, TypeScript, and Tailwind CSS.

## Features

- **Real-time Chat Interface**: Interactive chat area with message history and smooth animations
- **System Monitoring**: Live RAM usage graphs and system statistics
- **Tool Management**: Toggle AI tools (Brave Search, Planning Module, Voice Transcription)
- **API Key Management**: View and manage API keys for OpenAI and Anthropic
- **System Status**: Monitor database, API server, and WebSocket connections
- **Glassmorphism Design**: Modern dark theme with glassmorphic UI elements

## Tech Stack

- **Framework**: Next.js 14
- **Language**: TypeScript
- **Styling**: Tailwind CSS
- **Icons**: lucide-react
- **State Management**: React Hooks

## Getting Started

### Prerequisites

- Node.js 18+ and npm/yarn

### Installation

1. Install dependencies:
```bash
npm install
# or
yarn install
```

2. Run the development server:
```bash
npm run dev
# or
yarn dev
```

3. Open [http://localhost:3000](http://localhost:3000) in your browser

### Build for Production

```bash
npm run build
npm start
```

## Project Structure

```
ui/
├── components/
│   ├── Sidebar.tsx         # Left navigation sidebar
│   ├── ChatArea.tsx        # Main chat interface
│   ├── ControlPanel.tsx    # Right control panel
│   └── StatsGraph.tsx      # Real-time stats visualization
├── pages/
│   ├── _app.tsx           # App wrapper
│   ├── _document.tsx      # Document structure
│   └── index.tsx          # Home page
├── styles/
│   └── globals.css        # Global styles and utilities
├── dashboard.tsx          # Main dashboard component
├── package.json           # Dependencies
├── next.config.js         # Next.js configuration
├── tailwind.config.js     # Tailwind CSS configuration
└── tsconfig.json          # TypeScript configuration
```

## API Integration

The dashboard expects a `/api/stats` endpoint that returns:

```json
{
  "ram_usage": 45.2,
  "uptime": "2h 34m"
}
```

Configure the backend proxy in `next.config.js`:

```javascript
async rewrites() {
  return [
    {
      source: '/api/:path*',
      destination: 'http://localhost:8080/api/:path*',
    },
  ];
}
```

## Design System

### Colors
- **Primary**: `#22c55e` (Green)
- **Background**: Black with subtle white overlays
- **Text**: White with varying opacity levels

### Styling Approach
- Glassmorphism effects with `backdrop-blur`
- Smooth transitions and animations
- Responsive design with Tailwind utilities
- Custom scrollbar styling

## Customization

### Modify Theme Colors

Edit `tailwind.config.js`:

```javascript
theme: {
  extend: {
    colors: {
      primary: '#22c55e', // Change primary color
    },
  },
}
```

### Add New Navigation Items

Edit `components/Sidebar.tsx` and add to the `navItems` array.

### Customize API Endpoint

Edit `next.config.js` to point to your backend server.

## License

MIT
