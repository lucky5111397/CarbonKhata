/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ['class'],
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          '"Inter"',
          '"Nirmala UI"',
          '"Noto Sans Devanagari"',
          '"Segoe UI"',
          'system-ui',
          '-apple-system',
          'sans-serif',
        ],
        mono: [
          'ui-monospace',
          'SFMono-Regular',
          'Menlo',
          'Monaco',
          'Consolas',
          '"Liberation Mono"',
          'monospace',
        ],
      },
      borderRadius: {
        xl: 'calc(var(--radius) + 2px)',
        lg: 'var(--radius)',
        md: 'calc(var(--radius) - 2px)',
        sm: 'calc(var(--radius) - 4px)',
      },
      colors: {
        background: 'hsl(var(--background))',
        foreground: 'hsl(var(--foreground))',
        card: {
          DEFAULT: 'hsl(var(--card))',
          foreground: 'hsl(var(--card-foreground))',
        },
        popover: {
          DEFAULT: 'hsl(var(--popover))',
          foreground: 'hsl(var(--popover-foreground))',
        },
        primary: {
          DEFAULT: 'hsl(var(--primary))',
          foreground: 'hsl(var(--primary-foreground))',
          hover: 'hsl(var(--primary-hover))',
        },
        secondary: {
          DEFAULT: 'hsl(var(--secondary))',
          foreground: 'hsl(var(--secondary-foreground))',
        },
        muted: {
          DEFAULT: 'hsl(var(--muted))',
          foreground: 'hsl(var(--muted-foreground))',
        },
        accent: {
          DEFAULT: 'hsl(var(--accent))',
          foreground: 'hsl(var(--accent-foreground))',
        },
        destructive: {
          DEFAULT: 'hsl(var(--destructive))',
          foreground: 'hsl(var(--destructive-foreground))',
        },
        success: {
          DEFAULT: 'hsl(var(--success))',
          foreground: 'hsl(var(--success-foreground))',
          surface: 'hsl(var(--success-surface))',
        },
        warning: {
          DEFAULT: 'hsl(var(--warning))',
          foreground: 'hsl(var(--warning-foreground))',
          surface: 'hsl(var(--warning-surface))',
        },
        info: {
          DEFAULT: 'hsl(var(--info))',
          foreground: 'hsl(var(--info-foreground))',
          surface: 'hsl(var(--info-surface))',
        },
        border: 'hsl(var(--border))',
        input: 'hsl(var(--input))',
        ring: 'hsl(var(--ring))',
        chart: {
          1: 'hsl(var(--chart-1))',
          2: 'hsl(var(--chart-2))',
          3: 'hsl(var(--chart-3))',
          4: 'hsl(var(--chart-4))',
          5: 'hsl(var(--chart-5))',
        },
        sidebar: {
          DEFAULT: 'hsl(var(--sidebar-background))',
          foreground: 'hsl(var(--sidebar-foreground))',
          primary: 'hsl(var(--sidebar-primary))',
          'primary-foreground': 'hsl(var(--sidebar-primary-foreground))',
          accent: 'hsl(var(--sidebar-accent))',
          'accent-foreground': 'hsl(var(--sidebar-accent-foreground))',
          border: 'hsl(var(--sidebar-border))',
          ring: 'hsl(var(--sidebar-ring))',
        },
        brand: {
          green: '#005F4B',
          emerald: '#00876C',
          navy: '#102A43',
          pearl: '#F7F7F2',
          obsidian: '#111416',
          highlight: '#62D6AC',
          surface: '#FFFFFF',
          ink: '#111416',
        },
        forest: {
          50: '#eef7f4',
          100: '#d4ece4',
          500: '#00876C',
          600: '#005F4B',
          700: '#004C3C',
          800: '#003B2F',
          900: '#002A22',
          950: '#001914',
        },
        carbon: {
          800: '#1B2022',
          900: '#111416',
          950: '#0B0D0E',
        },
      },
      boxShadow: {
        xs: '0 1px 2px 0 rgba(17, 20, 22, 0.04)',
        sm: '0 1px 3px 0 rgba(17, 20, 22, 0.06), 0 1px 2px -1px rgba(17, 20, 22, 0.04)',
        md: '0 4px 10px -2px rgba(17, 20, 22, 0.08), 0 2px 4px -2px rgba(17, 20, 22, 0.05)',
      },
      keyframes: {
        'ck-fade-in': {
          from: { opacity: '0' },
          to: { opacity: '1' },
        },
        'ck-fade-out': {
          from: { opacity: '1' },
          to: { opacity: '0' },
        },
        'ck-zoom-in': {
          from: { opacity: '0', transform: 'translate(-50%, -48%) scale(0.97)' },
          to: { opacity: '1', transform: 'translate(-50%, -50%) scale(1)' },
        },
        'ck-slide-in-right': {
          from: { transform: 'translateX(100%)' },
          to: { transform: 'translateX(0)' },
        },
        'ck-slide-out-right': {
          from: { transform: 'translateX(0)' },
          to: { transform: 'translateX(100%)' },
        },
        'ck-slide-in-left': {
          from: { transform: 'translateX(-100%)' },
          to: { transform: 'translateX(0)' },
        },
        'ck-slide-out-left': {
          from: { transform: 'translateX(0)' },
          to: { transform: 'translateX(-100%)' },
        },
        'ck-collapsible-down': {
          from: { height: '0', opacity: '0' },
          to: { height: 'var(--radix-collapsible-content-height)', opacity: '1' },
        },
        'ck-collapsible-up': {
          from: { height: 'var(--radix-collapsible-content-height)', opacity: '1' },
          to: { height: '0', opacity: '0' },
        },
      },
      animation: {
        'ck-fade-in': 'ck-fade-in 150ms ease-out',
        'ck-fade-out': 'ck-fade-out 120ms ease-in',
        'ck-zoom-in': 'ck-zoom-in 160ms ease-out',
        'ck-slide-in-right': 'ck-slide-in-right 200ms ease-out',
        'ck-slide-out-right': 'ck-slide-out-right 160ms ease-in',
        'ck-slide-in-left': 'ck-slide-in-left 200ms ease-out',
        'ck-slide-out-left': 'ck-slide-out-left 160ms ease-in',
        'ck-collapsible-down': 'ck-collapsible-down 180ms ease-out',
        'ck-collapsible-up': 'ck-collapsible-up 140ms ease-in',
      },
    },
  },
  plugins: [],
}
