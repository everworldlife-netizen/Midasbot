import React from 'react';
import Head from 'next/head';
import Dashboard from '../dashboard';

export default function Home() {
  return (
    <>
      <Head>
        <title>PicoClaw - Monitoring Dashboard</title>
        <meta name="description" content="PicoClaw AI Monitoring Dashboard" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <link rel="icon" href="/favicon.ico" />
      </Head>
      <Dashboard />
    </>
  );
}
