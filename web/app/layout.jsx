import './globals.css';

export const metadata = {
  title: 'NFL Model',
  description: 'Weekly NFL projections, picks and results',
};

export const viewport = { width: 'device-width', initialScale: 1, themeColor: '#0E141B' };

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;700&display=swap" />
      </head>
      <body>{children}</body>
    </html>
  );
}
